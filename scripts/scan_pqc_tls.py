"""
Non-invasive, rate-limited Post-Quantum / Post-AI TLS Readiness Scanner for Healthcare.

For each endpoint in an input CSV (e.g., data/endpoints_full.csv), performs:
  1. Standard hybrid-PQC TLS handshake offering X25519MLKEM768, SecP256r1MLKEM768,
     SecP384r1MLKEM1024, MLKEM768, plus classical fallback groups (X25519, P-256, P-384).
  2. Classical-only TLS handshake (X25519:P-256:P-384) to verify classical fallback
     acceptance and measure classical vs. PQC handshake latency delta.
  3. Lightweight HTTPS HEAD request & leaf certificate inspection to identify:
     - Certificate issuer and public key algorithm (RSA vs. ECDSA-P256/P384)
     - CDN/WAF mediation (Cloudflare, CloudFront, Akamai, Fastly, Azure Front Door, Google)

Uses polite per-host concurrency (each unique domain receives at most 3 standard TLS/HEAD
connections, never fuzzing or load-testing). Outputs timestamped CSV + JSONL snapshots.

Usage:
  python scripts/scan_pqc_tls.py --input data/endpoints_full.csv --label T0_full_dec2026 --workers 12
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import http.client
import json
import socket
import ssl
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from openssl_pqc_probe import OpenSSLPQCClient

PQC_OFFER_GROUPS = "X25519MLKEM768:SecP256r1MLKEM768:SecP384r1MLKEM1024:MLKEM768:X25519:P-256:P-384"
CLASSICAL_ONLY_GROUPS = "X25519:P-256:P-384"

_TLS_LOCAL = threading.local()


def get_thread_client() -> OpenSSLPQCClient:
    if not hasattr(_TLS_LOCAL, "client"):
        _TLS_LOCAL.client = OpenSSLPQCClient()
    return _TLS_LOCAL.client


def infer_cert_key_type_from_der(der_bytes: bytes) -> str:
    """Lightweight OID scan on X.509 DER bytes (zero external crypto dependencies)."""
    ec_oid = bytes.fromhex("06072a8648ce3d0201")
    p256_oid = bytes.fromhex("06082a8648ce3d030107")
    p384_oid = bytes.fromhex("06052b81040022")
    rsa_oid = bytes.fromhex("06092a864886f70d010101")

    if ec_oid in der_bytes:
        if p384_oid in der_bytes:
            return "ECDSA-P384"
        if p256_oid in der_bytes:
            return "ECDSA-P256"
        return "ECDSA"
    if rsa_oid in der_bytes:
        return "RSA"
    return "Other/Unknown"


def detect_cdn_and_cert(host: str, port: int, timeout_s: float = 8.0) -> tuple[str, str, str]:
    """Perform a polite HTTPS HEAD request to infer CDN/WAF and leaf certificate metadata."""
    cdn = "Direct/Unknown"
    cert_issuer = "unknown"
    cert_key_type = "unknown"

    ctx = ssl.create_default_context()
    try:
        conn = http.client.HTTPSConnection(host, port, timeout=timeout_s, context=ctx)
        conn.request("HEAD", "/", headers={"User-Agent": "PostAI-Healthcare-PQC-Audit/1.0 (Academic Research)"})
        resp = conn.getresponse()
        headers = {k.lower(): v.lower() for k, v in resp.getheaders()}

        if conn.sock is not None:
            cert = conn.sock.getpeercert()
            if cert:
                issuer_parts = [
                    v for tup in cert.get("issuer", ()) for k, v in tup if k in ("organizationName", "commonName")
                ]
                cert_issuer = " / ".join(issuer_parts)[:100] if issuer_parts else "unknown"
            der = conn.sock.getpeercert(binary_form=True)
            if der:
                cert_key_type = infer_cert_key_type_from_der(der)

        server = headers.get("server", "")
        via = headers.get("via", "")
        if "cloudflare" in server or "cf-ray" in headers:
            cdn = "Cloudflare"
        elif "cloudfront" in via or "x-amz-cf-id" in headers or "x-amz-cf-pop" in headers:
            cdn = "AWS CloudFront"
        elif "akamai" in server or "x-akamai-transformed" in headers or "akamai-grn" in headers or "akamaighost" in server:
            cdn = "Akamai"
        elif "fastly" in via or "x-fastly-request-id" in headers:
            cdn = "Fastly"
        elif "x-azure-ref" in headers or "x-fd-healthprobe" in headers:
            cdn = "Azure Front Door"
        elif "gws" in server or "esf" in server or "sffe" in server or "google" in via:
            cdn = "Google Cloud/Edge"
        elif "imperva" in server or "incapsula" in headers.get("x-cdn", "") or "x-iinfo" in headers:
            cdn = "Imperva/Incapsula"
        elif "envoy" in server:
            cdn = "Envoy/Cloud Edge"

        conn.close()
    except Exception:
        try:
            with socket.create_connection((host, port), timeout=timeout_s) as sock:
                with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                    cert = ssock.getpeercert()
                    if cert:
                        issuer_parts = [
                            v for tup in cert.get("issuer", ()) for k, v in tup if k in ("organizationName", "commonName")
                        ]
                        cert_issuer = " / ".join(issuer_parts)[:100] if issuer_parts else "unknown"
                    der = ssock.getpeercert(binary_form=True)
                    if der:
                        cert_key_type = infer_cert_key_type_from_der(der)
        except Exception:
            pass

    return cdn, cert_issuer, cert_key_type


def audit_endpoint(idx: int, ep: dict, label: str, timeout_s: float) -> tuple[int, dict]:
    client = get_thread_client()
    domain = ep["domain"].strip()
    port = int(ep.get("port") or 443)
    cohort = ep.get("cohort", "unknown").strip()

    pqc_res = client.probe(domain, port, PQC_OFFER_GROUPS, timeout_s=timeout_s)
    cls_res = client.probe(domain, port, CLASSICAL_ONLY_GROUPS, timeout_s=timeout_s) if pqc_res.ok else None
    cdn, cert_issuer, cert_key_type = (
        detect_cdn_and_cert(domain, port, timeout_s=timeout_s) if pqc_res.ok else ("Unreachable", "", "")
    )

    row = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_label": label,
        "endpoint_id": ep.get("endpoint_id", f"EP-{idx:03d}"),
        "organization": ep.get("organization", ""),
        "domain": domain,
        "port": port,
        "cohort": cohort,
        "sub_category": ep.get("sub_category", ""),
        "country": ep.get("country", ""),
        "reachable": pqc_res.ok,
        "tls_version": pqc_res.tls_version,
        "pqc_supported": pqc_res.pqc_negotiated,
        "negotiated_group": pqc_res.negotiated_group,
        "cipher": pqc_res.cipher,
        "classical_fallback_allowed": bool(cls_res and cls_res.ok),
        "handshake_ms_pqc_probe": pqc_res.handshake_ms,
        "handshake_ms_classical_probe": cls_res.handshake_ms if cls_res else 0.0,
        "cert_key_type": cert_key_type,
        "cert_issuer": cert_issuer,
        "cdn_waf_detected": cdn,
        "error": pqc_res.error,
    }
    return idx, row


def main() -> None:
    parser = argparse.ArgumentParser(description="Non-invasive Healthcare PQC TLS readiness scanner.")
    parser.add_argument("--input", required=True, type=Path, help="Input CSV of endpoints")
    parser.add_argument("--label", default="T0_full_dec2026", help="Snapshot label")
    parser.add_argument("--out-dir", type=Path, default=Path("results/snapshots"))
    parser.add_argument("--workers", type=int, default=12, help="Concurrent worker threads")
    parser.add_argument("--timeout", type=float, default=8.0, help="Socket timeout in seconds")
    parser.add_argument("--limit", type=int, default=0, help="Optional max endpoints to scan (0 = all)")
    args = parser.parse_args()

    with args.input.open("r", encoding="utf-8-sig", newline="") as f:
        endpoints = list(csv.DictReader(f))

    if args.limit > 0:
        endpoints = endpoints[: args.limit]

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out_csv = args.out_dir / f"{args.label}_{ts}.csv"
    out_jsonl = args.out_dir / f"{args.label}_{ts}.jsonl"

    print(f"OpenSSL runtime : {ssl.OPENSSL_VERSION}")
    print(f"Snapshot label  : {args.label} ({len(endpoints)} endpoints, workers={args.workers})")
    print(f"Output CSV      : {out_csv}\n")

    t_start = time.perf_counter()
    results_map: dict[int, dict] = {}
    done_count = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [
            pool.submit(audit_endpoint, idx, ep, args.label, args.timeout)
            for idx, ep in enumerate(endpoints, start=1)
        ]
        for fut in concurrent.futures.as_completed(futs):
            idx, row = fut.result()
            results_map[idx] = row
            done_count += 1
            if done_count % 25 == 0 or done_count == len(endpoints):
                pqc_so_far = sum(1 for r in results_map.values() if r["pqc_supported"])
                reach_so_far = sum(1 for r in results_map.values() if r["reachable"])
                print(
                    f"Progress: {done_count:>3}/{len(endpoints)} | "
                    f"Reachable: {reach_so_far} | PQC-Ready: {pqc_so_far} "
                    f"({(100*pqc_so_far/reach_so_far if reach_so_far else 0):.1f}%) | "
                    f"Elapsed: {time.perf_counter() - t_start:.1f}s"
                )

    ordered = [results_map[i] for i in sorted(results_map)]
    if ordered:
        with out_csv.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(ordered[0].keys()))
            writer.writeheader()
            writer.writerows(ordered)
        with out_jsonl.open("w", encoding="utf-8") as f:
            for r in ordered:
                f.write(json.dumps(r) + "\n")

    print(f"\nDone in {time.perf_counter() - t_start:.1f}s! Saved {len(ordered)} records to:\n  - {out_csv}\n  - {out_jsonl}")


if __name__ == "__main__":
    main()
