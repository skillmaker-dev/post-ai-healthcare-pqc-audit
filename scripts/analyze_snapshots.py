"""
Statistical analysis for Post-AI Healthcare PQC TLS readiness snapshots.

Computes:
  - Overall & per-cohort PQC readiness rates with 95% Wilson score CIs
  - CDN-mediated vs. Direct/Origin PQC readiness breakdown
  - Certificate key-type & TLS version distributions
  - Pearson Chi-square test across cohorts
  - Paired McNemar's test when comparing longitudinal snapshots (--t0 and --t1)

Usage:
  python scripts/analyze_snapshots.py --t0 results/snapshots/T0_dec2026_*.csv
  python scripts/analyze_snapshots.py --t0 results/snapshots/T0_*.csv --t1 results/snapshots/T1_*.csv
"""

import argparse
import csv
import math
from collections import Counter, defaultdict
from pathlib import Path


def load_snapshot(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def as_bool(val) -> bool:
    return str(val).strip().lower() in {"true", "1", "yes"}


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """95% Wilson score confidence interval for a binomial proportion."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def chi_square_2xk(counts: list[tuple[int, int]]) -> tuple[float, int]:
    """Pearson chi-square statistic for k groups of (successes, failures)."""
    total_s = sum(s for s, _ in counts)
    total_f = sum(f for _, f in counts)
    grand = total_s + total_f
    if grand == 0 or total_s == 0 or total_f == 0:
        return (0.0, max(0, len(counts) - 1))
    chi2 = 0.0
    for s, f in counts:
        row = s + f
        if row == 0:
            continue
        es = row * total_s / grand
        ef = row * total_f / grand
        if es > 0:
            chi2 += ((s - es) ** 2) / es
        if ef > 0:
            chi2 += ((f - ef) ** 2) / ef
    return (chi2, len(counts) - 1)


def try_p_value_chi2(chi2: float, df: int) -> str:
    try:
        from scipy.stats import chi2 as sp_chi2  # type: ignore

        return f"{sp_chi2.sf(chi2, df):.4g}"
    except Exception:
        return "install scipy for exact p-value"


def try_mcnemar(b: int, c: int) -> str:
    """Exact binomial two-sided McNemar p-value for discordant pairs (b, c)."""
    n = b + c
    if n == 0:
        return "p = 1.0000 (no discordant pairs)"
    # Exact two-sided binomial probability without external deps
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n)
    p = min(1.0, 2.0 * tail)
    return f"b={b} (adopted), c={c} (regressed), exact two-sided p = {p:.4g}"


def summarize_snapshot(rows: list[dict], title: str) -> None:
    reachable = [r for r in rows if as_bool(r.get("reachable"))]
    total = len(rows)
    n_reach = len(reachable)
    n_pqc = sum(1 for r in reachable if as_bool(r.get("pqc_supported")))
    lo, hi = wilson_ci(n_pqc, n_reach)

    print(f"\n{'=' * 72}")
    print(f"SNAPSHOT SUMMARY: {title}")
    print(f"{'=' * 72}")
    print(f"Total endpoints listed : {total}")
    print(f"Reachable endpoints    : {n_reach} ({(100*n_reach/total if total else 0):.1f}%)")
    print(
        f"Overall PQC readiness  : {n_pqc}/{n_reach} "
        f"({(100*n_pqc/n_reach if n_reach else 0):.1f}%, 95% Wilson CI: {100*lo:.1f}%–{100*hi:.1f}%)"
    )

    # Cohort breakdown
    by_cohort: dict[str, list[dict]] = defaultdict(list)
    for r in reachable:
        by_cohort[r.get("cohort", "unknown")].append(r)

    print("\n--- PQC Readiness by Healthcare Cohort ---")
    print(f"{'Cohort':<28} {'PQC Ready':>10} {'Rate':>8} {'95% Wilson CI':>16} {'TLS 1.3':>10}")
    chi_cells = []
    for cohort in sorted(by_cohort):
        grp = by_cohort[cohort]
        n = len(grp)
        k = sum(1 for r in grp if as_bool(r.get("pqc_supported")))
        t13 = sum(1 for r in grp if r.get("tls_version") == "TLSv1.3")
        clo, chi = wilson_ci(k, n)
        chi_cells.append((k, n - k))
        print(
            f"{cohort:<28} {f'{k}/{n}':>10} {100*k/n:>7.1f}% "
            f"{f'{100*clo:.1f}%-{100*chi:.1f}%':>16} {f'{t13}/{n}':>10}"
        )

    if len(chi_cells) >= 2:
        chi2_val, df = chi_square_2xk(chi_cells)
        p_str = try_p_value_chi2(chi2_val, df)
        print(f"Across-cohort Pearson chi2 = {chi2_val:.3f} (df={df}, p={p_str})")

    # CDN vs Direct breakdown
    cdn_groups: dict[str, list[dict]] = defaultdict(list)
    for r in reachable:
        cdn = r.get("cdn_waf_detected", "Direct/Unknown") or "Direct/Unknown"
        bucket = "CDN-Mediated" if cdn != "Direct/Unknown" else "Direct/Origin"
        cdn_groups[bucket].append(r)

    print("\n--- CDN-Mediated vs. Direct/Origin PQC Readiness ---")
    for bucket in ["CDN-Mediated", "Direct/Origin"]:
        grp = cdn_groups.get(bucket, [])
        n = len(grp)
        k = sum(1 for r in grp if as_bool(r.get("pqc_supported")))
        clo, chi = wilson_ci(k, n)
        rate = (100 * k / n) if n else 0.0
        print(f"{bucket:<18} {k:>3}/{n:<3} ({rate:>5.1f}%, 95% CI: {100*clo:.1f}%–{100*chi:.1f}%)")

    # Top CDN providers
    cdn_counts = Counter(r.get("cdn_waf_detected", "Direct/Unknown") for r in reachable)
    print("\n--- Infrastructure / CDN Breakdown ---")
    for name, cnt in cdn_counts.most_common():
        pqc_cnt = sum(
            1 for r in reachable
            if r.get("cdn_waf_detected") == name and as_bool(r.get("pqc_supported"))
        )
        print(f"  {name:<22}: {cnt:>3} endpoints ({pqc_cnt} PQC-ready)")

    # Negotiated PQC groups & Cert key types
    groups = Counter(r.get("negotiated_group", "unknown") for r in reachable)
    certs = Counter(r.get("cert_key_type", "unknown") for r in reachable)
    print("\n--- Negotiated Key Exchange Groups ---")
    for g, cnt in groups.most_common():
        print(f"  {g:<28}: {cnt}")
    print("\n--- Leaf Certificate Key Types ---")
    for c, cnt in certs.most_common():
        print(f"  {c:<28}: {cnt}")


def compare_longitudinal(t0_rows: list[dict], t1_rows: list[dict]) -> None:
    m0 = {r["domain"]: r for r in t0_rows if as_bool(r.get("reachable"))}
    m1 = {r["domain"]: r for r in t1_rows if as_bool(r.get("reachable"))}
    paired = sorted(set(m0) & set(m1))

    adopted = 0    # T0=False -> T1=True
    regressed = 0  # T0=True  -> T1=False
    both_yes = 0
    both_no = 0
    newly_adopted_domains = []

    for dom in paired:
        p0 = as_bool(m0[dom].get("pqc_supported"))
        p1 = as_bool(m1[dom].get("pqc_supported"))
        if p0 and p1:
            both_yes += 1
        elif not p0 and not p1:
            both_no += 1
        elif not p0 and p1:
            adopted += 1
            newly_adopted_domains.append((dom, m1[dom].get("cohort", "")))
        else:
            regressed += 1

    print(f"\n{'=' * 72}")
    print(f"LONGITUDINAL COMPARISON (T0 vs. T1) — Paired Reachable Endpoints: {len(paired)}")
    print(f"{'=' * 72}")
    print(f"Remained PQC-ready   : {both_yes}")
    print(f"Remained Classical   : {both_no}")
    print(f"Newly Adopted PQC    : {adopted}")
    print(f"Regressed to Classic : {regressed}")
    print(f"Exact McNemar's Test : {try_mcnemar(adopted, regressed)}")
    if newly_adopted_domains:
        print("\nNewly PQC-enabled domains:")
        for dom, cohort in newly_adopted_domains:
            print(f"  + {dom} ({cohort})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze Healthcare PQC TLS audit snapshots.")
    parser.add_argument("--t0", required=True, type=Path, help="Path to T0 baseline CSV snapshot")
    parser.add_argument("--t1", required=False, type=Path, help="Optional path to T1 follow-up CSV snapshot")
    args = parser.parse_args()

    t0_rows = load_snapshot(args.t0)
    summarize_snapshot(t0_rows, args.t0.name)

    if args.t1:
        t1_rows = load_snapshot(args.t1)
        summarize_snapshot(t1_rows, args.t1.name)
        compare_longitudinal(t0_rows, t1_rows)


if __name__ == "__main__":
    main()
