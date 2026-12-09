"""
Aggregate one or more PQC TLS snapshot CSVs into docs/data/history.json
for the minimalist GitHub Pages longitudinal tracker.

Privacy / Responsible Disclosure Policy:
- Exports ONLY aggregated cohort-level and CDN-stratified totals.
- NEVER exports individual hospital domains or per-host vulnerability flags.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "docs" / "data" / "history.json"

COHORT_KEYS = [
    "healthcare_ai_llm",
    "telehealth_digital_health",
    "hospital_web_portal",
    "hospital_fhir_api",
]


def _is_true(val: str) -> bool:
    return str(val).strip().lower() in ("true", "1", "yes")


def summarize_snapshot(csv_path: Path) -> dict:
    rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8", newline="")))
    if not rows:
        raise ValueError(f"Empty snapshot CSV: {csv_path}")

    timestamps = [r.get("timestamp_utc", "") for r in rows if r.get("timestamp_utc")]
    ts = sorted(timestamps)[0] if timestamps else ""
    date_str = ts[:10] if len(ts) >= 10 else csv_path.stem
    label = rows[0].get("snapshot_label") or csv_path.stem

    reachable = [r for r in rows if _is_true(r.get("reachable", ""))]
    pqc = [r for r in reachable if _is_true(r.get("pqc_supported", ""))]
    tls13 = [r for r in reachable if r.get("tls_version", "").strip() == "TLSv1.3"]
    tls12 = [r for r in reachable if r.get("tls_version", "").strip() == "TLSv1.2"]

    cohorts = {}
    for c in COHORT_KEYS:
        c_all = [r for r in rows if r.get("cohort") == c]
        c_reach = [r for r in c_all if _is_true(r.get("reachable", ""))]
        c_pqc = [r for r in c_reach if _is_true(r.get("pqc_supported", ""))]
        c_t12 = [r for r in c_reach if r.get("tls_version", "").strip() == "TLSv1.2"]
        cohorts[c] = {
            "listed": len(c_all),
            "reachable": len(c_reach),
            "pqc": len(c_pqc),
            "rate_pct": round(100.0 * len(c_pqc) / len(c_reach), 1) if c_reach else 0.0,
            "tls12_only": len(c_t12),
        }

    cdn_rows = [
        r for r in reachable
        if r.get("cdn_waf_detected", "Direct/Unknown").strip() not in ("", "Direct/Unknown", "unknown")
    ]
    non_cdn_rows = [r for r in reachable if r not in cdn_rows]
    cdn_pqc = [r for r in cdn_rows if _is_true(r.get("pqc_supported", ""))]
    non_cdn_pqc = [r for r in non_cdn_rows if _is_true(r.get("pqc_supported", ""))]

    cert_counts = Counter(
        (r.get("cert_key_type") or "unknown").strip() for r in reachable
    )
    inspected_certs = sum(v for k, v in cert_counts.items() if k.lower() != "unknown")
    pqc_certs = sum(
        v for k, v in cert_counts.items()
        if any(tok in k.upper() for tok in ("ML-DSA", "SLH-DSA", "FALCON", "DILITHIUM", "PQC"))
    )

    return {
        "date": date_str,
        "timestamp_utc": ts,
        "label": label,
        "total_listed": len(rows),
        "reachable": len(reachable),
        "pqc_ready": len(pqc),
        "pqc_rate_pct": round(100.0 * len(pqc) / len(reachable), 1) if reachable else 0.0,
        "tls13_count": len(tls13),
        "tls12_count": len(tls12),
        "cdn_mediated": {
            "total": len(cdn_rows),
            "pqc": len(cdn_pqc),
            "rate_pct": round(100.0 * len(cdn_pqc) / len(cdn_rows), 1) if cdn_rows else 0.0,
        },
        "non_cdn": {
            "total": len(non_cdn_rows),
            "pqc": len(non_cdn_pqc),
            "rate_pct": round(100.0 * len(non_cdn_pqc) / len(non_cdn_rows), 1) if non_cdn_rows else 0.0,
        },
        "certificates": {
            "inspected": inspected_certs,
            "pqc": pqc_certs,
            "rsa": cert_counts.get("RSA", 0),
            "ecdsa_p256": cert_counts.get("ECDSA-P256", 0),
            "uninspected": cert_counts.get("unknown", 0),
        },
        "cohorts": cohorts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Update docs/data/history.json from snapshot CSV(s).")
    parser.add_argument("snapshots", nargs="+", type=Path, help="Snapshot CSV file(s) to ingest.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output JSON path.")
    args = parser.parse_args()

    existing: list[dict] = []
    if args.out.exists():
        try:
            payload = json.loads(args.out.read_text(encoding="utf-8"))
            existing = payload.get("snapshots", [])
        except Exception:
            existing = []

    by_date = {item["date"]: item for item in existing if "date" in item}
    for snap in args.snapshots:
        entry = summarize_snapshot(snap)
        by_date[entry["date"]] = entry

    ordered = sorted(by_date.values(), key=lambda x: x["date"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(
            {
                "protocol": "OpenSSL 3.5+ Non-Invasive Clinical PQC TLS Audit (X25519MLKEM768)",
                "note": "Aggregated cohort-level counts only; individual hospital hostnames are intentionally omitted.",
                "updated_utc": ordered[-1]["timestamp_utc"] if ordered else "",
                "snapshots": ordered,
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(ordered)} snapshot(s) to {args.out}")


if __name__ == "__main__":
    main()
