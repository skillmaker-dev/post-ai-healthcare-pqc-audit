"""
Low-level OpenSSL 3.5+ TLS 1.3 PQC probe using ctypes against Python's bundled libssl-3.

Provides exact control over TLS 1.3 key-exchange groups (SSL_CTX_set1_groups_list) and
exact readout of the negotiated group (SSL_get_negotiated_group / SSL_group_to_name),
supporting X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024, MLKEM768, and classical
groups without requiring external openssl binaries or Docker.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import platform
import socket
import ssl
import struct
import sys
import time
from dataclasses import dataclass

# OpenSSL 3.x SSL_ctrl / SSL_CTX_ctrl command constants
SSL_CTRL_SET_TLSEXT_HOSTNAME = 55
SSL_CTRL_SET_GROUPS_LIST = 92
SSL_CTRL_GET_NEGOTIATED_GROUP = 134

PQC_GROUP_NAMES = {
    "X25519MLKEM768",
    "SecP256r1MLKEM768",
    "SecP384r1MLKEM1024",
    "MLKEM512",
    "MLKEM768",
    "MLKEM1024",
    "X25519Kyber768Draft00",
    "X25519Kyber768Draft00Old",
}


@dataclass
class HandshakeResult:
    ok: bool
    tls_version: str
    negotiated_group: str
    cipher: str
    handshake_ms: float
    pqc_negotiated: bool
    error: str = ""


class OpenSSLPQCClient:
    """Thin ctypes wrapper around OpenSSL 3.5+ libssl for PQC group negotiation."""

    def __init__(self) -> None:
        self.libssl = self._load_libssl()
        self._bind_prototypes()

    @staticmethod
    def _load_libssl() -> ctypes.CDLL:
        system = platform.system()
        if system == "Windows":
            dll_dir = os.path.join(sys.base_prefix, "DLLs")
            if os.path.isdir(dll_dir):
                os.add_dll_directory(dll_dir)
                for candidate in ("libssl-3.dll", "libssl-3-x64.dll"):
                    full = os.path.join(dll_dir, candidate)
                    if os.path.exists(full):
                        return ctypes.CDLL(full)
        else:
            lib_dir = os.path.join(sys.base_prefix, "lib")
            if os.path.isdir(lib_dir):
                for candidate in ("libssl.so.3", "libssl.3.dylib", "libssl.so", "libssl.dylib"):
                    full = os.path.join(lib_dir, candidate)
                    if os.path.exists(full):
                        return ctypes.CDLL(full)
        found = ctypes.util.find_library("ssl")
        if found:
            return ctypes.CDLL(found)
        raise RuntimeError(
            "Could not load OpenSSL 3.5+ libssl shared library. "
            f"Python ssl reports: {ssl.OPENSSL_VERSION}"
        )

    def _bind_prototypes(self) -> None:
        lib = self.libssl
        lib.TLS_client_method.restype = ctypes.c_void_p
        lib.SSL_CTX_new.argtypes = [ctypes.c_void_p]
        lib.SSL_CTX_new.restype = ctypes.c_void_p
        lib.SSL_CTX_free.argtypes = [ctypes.c_void_p]
        lib.SSL_CTX_ctrl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
        lib.SSL_CTX_ctrl.restype = ctypes.c_long
        lib.SSL_new.argtypes = [ctypes.c_void_p]
        lib.SSL_new.restype = ctypes.c_void_p
        lib.SSL_free.argtypes = [ctypes.c_void_p]
        lib.SSL_set_fd.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.SSL_set_fd.restype = ctypes.c_int
        lib.SSL_ctrl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
        lib.SSL_ctrl.restype = ctypes.c_long
        lib.SSL_connect.argtypes = [ctypes.c_void_p]
        lib.SSL_connect.restype = ctypes.c_int
        lib.SSL_shutdown.argtypes = [ctypes.c_void_p]
        lib.SSL_shutdown.restype = ctypes.c_int
        lib.SSL_get_version.argtypes = [ctypes.c_void_p]
        lib.SSL_get_version.restype = ctypes.c_char_p
        lib.SSL_get_current_cipher.argtypes = [ctypes.c_void_p]
        lib.SSL_get_current_cipher.restype = ctypes.c_void_p
        lib.SSL_CIPHER_get_name.argtypes = [ctypes.c_void_p]
        lib.SSL_CIPHER_get_name.restype = ctypes.c_char_p
        lib.SSL_group_to_name.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.SSL_group_to_name.restype = ctypes.c_char_p

    @staticmethod
    def _apply_blocking_timeouts(sock: socket.socket, timeout_s: float) -> None:
        sock.settimeout(None)
        if platform.system() == "Windows":
            ms = int(timeout_s * 1000)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVTIMEO, struct.pack("I", ms))
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack("I", ms))
        else:
            sec = int(timeout_s)
            usec = int((timeout_s - sec) * 1_000_000)
            tv = struct.pack("ll", sec, usec)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVTIMEO, tv)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, tv)

    def probe(self, host: str, port: int, groups: str, timeout_s: float = 8.0) -> HandshakeResult:
        lib = self.libssl
        ctx = lib.SSL_CTX_new(lib.TLS_client_method())
        if not ctx:
            return HandshakeResult(False, "", "", "", 0.0, False, "SSL_CTX_new failed")

        ssl_obj = None
        sock = None
        try:
            ok_grp = lib.SSL_CTX_ctrl(ctx, SSL_CTRL_SET_GROUPS_LIST, 0, ctypes.c_char_p(groups.encode("ascii")))
            if ok_grp != 1:
                return HandshakeResult(False, "", "", "", 0.0, False, f"Invalid groups list: {groups}")

            t0 = time.perf_counter()
            sock = socket.create_connection((host, port), timeout=timeout_s)
            self._apply_blocking_timeouts(sock, timeout_s)

            ssl_obj = lib.SSL_new(ctx)
            lib.SSL_set_fd(ssl_obj, sock.fileno())
            lib.SSL_ctrl(ssl_obj, SSL_CTRL_SET_TLSEXT_HOSTNAME, 0, ctypes.c_char_p(host.encode("idna")))

            rc = lib.SSL_connect(ssl_obj)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if rc != 1:
                return HandshakeResult(False, "", "", "", round(elapsed_ms, 2), False, f"SSL_connect returned {rc}")

            ver_b = lib.SSL_get_version(ssl_obj)
            version = ver_b.decode("ascii", errors="replace") if ver_b else ""

            cipher_ptr = lib.SSL_get_current_cipher(ssl_obj)
            cipher_b = lib.SSL_CIPHER_get_name(cipher_ptr) if cipher_ptr else b""
            cipher = cipher_b.decode("ascii", errors="replace") if cipher_b else ""

            gid = lib.SSL_ctrl(ssl_obj, SSL_CTRL_GET_NEGOTIATED_GROUP, 0, None)
            gname_b = lib.SSL_group_to_name(ssl_obj, int(gid)) if gid else None
            group = gname_b.decode("ascii", errors="replace") if gname_b else "unknown"

            is_pqc = (group in PQC_GROUP_NAMES) or ("MLKEM" in group.upper()) or ("KYBER" in group.upper())
            lib.SSL_shutdown(ssl_obj)
            return HandshakeResult(True, version, group, cipher, round(elapsed_ms, 2), is_pqc)
        except Exception as exc:
            return HandshakeResult(False, "", "", "", 0.0, False, f"{type(exc).__name__}: {exc}")
        finally:
            if ssl_obj:
                lib.SSL_free(ssl_obj)
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass
            lib.SSL_CTX_free(ctx)
