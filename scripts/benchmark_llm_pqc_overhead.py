"""
Paired Interleaved Benchmark: Hybrid PQC TLS Handshake Overhead vs. Clinical LLM Latency.

Measures repeated live TLS 1.3 handshake latencies using OpenSSL 3.5+ (via openssl_pqc_probe.py)
for:
  1. Classical key exchange (X25519)
  2. Hybrid Post-Quantum key exchange (X25519MLKEM768)
against a PQC-capable public LLM/AI API endpoint (default: api.anthropic.com), and computes
relative latency overhead against realistic Clinical LLM / RAG response times (500 ms to 5,000 ms)
to empirically test Hypothesis H3.

Usage:
  python scripts/benchmark_llm_pqc_overhead.py --host api.anthropic.com --runs 25
"""

from __future__ import annotations

import argparse
import csv
import json
import ssl
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from openssl_pqc_probe import OpenSSLPQCClient


def measure_interleaved(
    client: OpenSSLPQCClient, host: str, port: int, runs: int, warmup: int = 3
) -> tuple[list[float], list[float]]:
    """Alternate classical X25519 and hybrid X25519MLKEM768 per trial to eliminate temporal network drift."""
    cls_ms: list[float] = []
    pqc_ms: list[float] = []
    for i in range(runs + warmup):
        r_cls = client.probe(host, port, "X25519", timeout_s=10.0)
        time.sleep(0.10)
        r_pqc = client.probe(host, port, "X25519MLKEM768", timeout_s=10.0)
        time.sleep(0.10)
        if not r_cls.ok or not r_pqc.ok:
            raise RuntimeError(f"Handshake failed for {host}: cls={r_cls.error}, pqc={r_pqc.error}")
        if r_cls.tls_version != "TLSv1.3" or r_pqc.tls_version != "TLSv1.3":
            raise RuntimeError(f"Expected TLSv1.3 for {host}: cls={r_cls.tls_version}, pqc={r_pqc.tls_version}")
        if r_cls.negotiated_group.lower() != "x25519" or r_pqc.negotiated_group != "X25519MLKEM768":
            raise RuntimeError(
                f"Unexpected negotiated group for {host}: cls={r_cls.negotiated_group}, pqc={r_pqc.negotiated_group}"
            )
        if i >= warmup:
            cls_ms.append(r_cls.handshake_ms)
            pqc_ms.append(r_pqc.handshake_ms)
    return cls_ms, pqc_ms


def pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark PQC TLS overhead vs clinical LLM latency.")
    parser.add_argument("--host", default="api.anthropic.com", help="PQC-capable LLM API host")
    parser.add_argument("--port", type=int, default=443)
    parser.add_argument("--runs", type=int, default=20, help="Measured handshakes per mode")
    parser.add_argument("--warmup", type=int, default=3, help="Warmup handshakes discarded")
    parser.add_argument("--out-dir", type=Path, default=Path("results/benchmarks"))
    args = parser.parse_args()

    client = OpenSSLPQCClient()
    print(f"OpenSSL runtime: {ssl.OPENSSL_VERSION}")
    print(f"Target host    : {args.host}:{args.port} ({args.runs} measured runs + {args.warmup} warmup)")

    classical_ms, pqc_ms = measure_interleaved(client, args.host, args.port, args.runs, args.warmup)

    med_cls = statistics.median(classical_ms)
    med_pqc = statistics.median(pqc_ms)
    paired_deltas = [p - c for c, p in zip(classical_ms, pqc_ms)]
    delta_ms = statistics.median(paired_deltas)

    print("\n--- TLS 1.3 Handshake Latency (TCP + TLS, Paired Alternating Trials) ---")
    print(f"Classical X25519        : median={med_cls:.2f} ms | p95={pct(classical_ms, 95):.2f} ms")
    print(f"Hybrid X25519MLKEM768   : median={med_pqc:.2f} ms | p95={pct(pqc_ms, 95):.2f} ms")
    print(f"Median Paired Delta     : {delta_ms:+.2f} ms")

    print("\n--- Relative Overhead vs. Clinical LLM / RAG Inference Latency ---")
    llm_scenarios = [
        ("Fast Clinical Triage / Short Extraction", 500.0),
        ("Standard Clinical Note Summarization", 1500.0),
        ("Multi-Document EHR RAG Synthesis", 3000.0),
        ("Complex Longitudinal Differential / Reasoning", 5000.0),
    ]
    rows = []
    for label, llm_ms in llm_scenarios:
        rel_pct = (delta_ms / llm_ms) * 100.0
        print(f"  {label:<46} ({llm_ms:>6.0f} ms): {rel_pct:+.3f}% overhead")
        rows.append({
            "scenario": label,
            "llm_inference_ms": llm_ms,
            "classical_median_ms": round(med_cls, 3),
            "pqc_median_ms": round(med_pqc, 3),
            "delta_ms": round(delta_ms, 3),
            "relative_overhead_pct": round(rel_pct, 4),
        })

    args.out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_json = args.out_dir / f"llm_pqc_overhead_{args.host}_{ts}.json"
    out_csv = args.out_dir / f"llm_pqc_overhead_{args.host}_{ts}.csv"

    out_json.write_text(
        json.dumps(
            {
                "timestamp_utc": ts,
                "openssl_version": ssl.OPENSSL_VERSION,
                "host": args.host,
                "runs": args.runs,
                "classical_ms": classical_ms,
                "pqc_ms": pqc_ms,
                "summary": rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nSaved benchmark artifacts to:\n  - {out_json}\n  - {out_csv}")


if __name__ == "__main__":
    main()
