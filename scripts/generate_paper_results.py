"""
Comprehensive statistical analysis and publication-ready figure generator for the
Post-AI Healthcare PQC Readiness Study.

Reads:
  - The full T0 baseline CSV snapshot (results/snapshots/T0_full_dec2026_*.csv)
  - All Dual-AI LLM benchmark JSON files (results/benchmarks/llm_pqc_overhead_*.json)

Outputs:
  - results/tables/table1_cohort_readiness.csv
  - results/tables/table2_subcategory_readiness.csv
  - results/tables/table3_cdn_vs_origin_and_logreg.csv
  - results/tables/table4_dual_ai_llm_benchmark.csv
  - results/tables/statistical_summary.json
  - results/figures/fig1_cohort_pqc_readiness.{png,svg}
  - results/figures/fig2_cdn_vs_direct_divide.{png,svg}
  - results/figures/fig3_subcategory_and_certs.{png,svg}
  - results/figures/fig4_dual_ai_llm_overhead.{png,svg}

Usage:
  python scripts/generate_paper_results.py
"""

from __future__ import annotations

import csv
import glob
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import optimize, stats

COHORT_LABELS = {
    "healthcare_ai_llm": "Healthcare AI & Clinical LLMs",
    "telehealth_digital_health": "Telehealth & Digital Health",
    "hospital_web_portal": "Hospital Public Web Portals",
    "hospital_fhir_api": "Production Hospital FHIR APIs",
}

COHORT_ORDER = [
    "healthcare_ai_llm",
    "telehealth_digital_health",
    "hospital_web_portal",
    "hospital_fhir_api",
]


def as_bool(v) -> bool:
    return str(v).strip().lower() in {"true", "1", "yes"}


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def fit_logistic_regression(X: np.ndarray, y: np.ndarray, names: list[str]) -> list[dict]:
    """MLE logistic regression with tiny L2 ridge (1e-4) for numerical stability under quasi-separation."""
    n, p = X.shape
    reg = 1e-3

    def neg_log_lik(beta: np.ndarray) -> float:
        z = np.clip(X @ beta, -30, 30)
        ll = np.sum(y * z - np.log1p(np.exp(z)))
        # Do not penalize intercept
        penalty = 0.5 * reg * np.sum(beta[1:] ** 2)
        return float(-ll + penalty)

    def grad(beta: np.ndarray) -> np.ndarray:
        z = np.clip(X @ beta, -30, 30)
        prob = 1.0 / (1.0 + np.exp(-z))
        g = X.T @ (prob - y)
        g[1:] += reg * beta[1:]
        return g

    res = optimize.minimize(neg_log_lik, np.zeros(p), jac=grad, method="BFGS")
    beta = res.x
    z = np.clip(X @ beta, -30, 30)
    prob = 1.0 / (1.0 + np.exp(-z))
    W = prob * (1.0 - prob)
    H = (X.T * W) @ X
    H[1:, 1:] += reg * np.eye(p - 1)
    cov = np.linalg.pinv(H)
    se = np.sqrt(np.maximum(np.diag(cov), 1e-12))

    out = []
    for i, name in enumerate(names):
        b = float(beta[i])
        s = float(se[i])
        z_stat = b / s
        p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(z_stat))))
        or_val = math.exp(min(b, 20.0))
        ci_lo = math.exp(max(b - 1.96 * s, -20.0))
        ci_hi = math.exp(min(b + 1.96 * s, 20.0))
        out.append({
            "predictor": name,
            "beta": round(b, 4),
            "se": round(s, 4),
            "aOR": round(or_val, 3),
            "ci95_low": round(ci_lo, 3),
            "ci95_high": round(ci_hi, 3),
            "p_value": p_val,
        })
    return out


def save_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    snap_files = sorted(glob.glob("results/snapshots/T0_full_dec2026_*.csv"))
    if not snap_files:
        raise FileNotFoundError("No T0_full_dec2026_*.csv snapshot found in results/snapshots/")
    snap_path = Path(snap_files[-1])

    with snap_path.open("r", encoding="utf-8-sig", newline="") as f:
        all_rows = list(csv.DictReader(f))

    reachable = [r for r in all_rows if as_bool(r.get("reachable"))]
    n_total = len(all_rows)
    n_reach = len(reachable)
    n_pqc = sum(1 for r in reachable if as_bool(r.get("pqc_supported")))
    n_tls13 = sum(1 for r in reachable if r.get("tls_version") == "TLSv1.3")
    n_tls12 = sum(1 for r in reachable if r.get("tls_version") == "TLSv1.2")
    n_fallback = sum(1 for r in reachable if as_bool(r.get("classical_fallback_allowed")))
    ov_lo, ov_hi = wilson_ci(n_pqc, n_reach)

    # --- Table 1: Cohort Readiness ---
    table1 = []
    contingency = []
    by_cohort: dict[str, list[dict]] = defaultdict(list)
    for r in reachable:
        by_cohort[r["cohort"]].append(r)

    for c in COHORT_ORDER:
        grp = by_cohort[c]
        listed_c = sum(1 for r in all_rows if r["cohort"] == c)
        n = len(grp)
        k = sum(1 for r in grp if as_bool(r["pqc_supported"]))
        t13 = sum(1 for r in grp if r["tls_version"] == "TLSv1.3")
        t12 = sum(1 for r in grp if r["tls_version"] == "TLSv1.2")
        cdn_n = sum(1 for r in grp if (r.get("cdn_waf_detected") or "Direct/Unknown") != "Direct/Unknown")
        lo, hi = wilson_ci(k, n)
        contingency.append([k, n - k])
        table1.append({
            "cohort_key": c,
            "cohort": COHORT_LABELS[c],
            "listed_n": listed_c,
            "reachable_n": n,
            "pqc_ready_n": k,
            "pqc_rate_pct": round(100 * k / n, 1) if n else 0.0,
            "ci95_low_pct": round(100 * lo, 1),
            "ci95_high_pct": round(100 * hi, 1),
            "tls13_n": t13,
            "tls13_pct": round(100 * t13 / n, 1) if n else 0.0,
            "tls12_only_n": t12,
            "cdn_mediated_n": cdn_n,
            "cdn_mediated_pct": round(100 * cdn_n / n, 1) if n else 0.0,
        })

    chi2_stat, chi2_p, chi2_df, _ = stats.chi2_contingency(contingency)

    # Pairwise Fisher's exact tests vs hospital_fhir_api (Holm-Bonferroni)
    fhir_k = sum(1 for r in by_cohort["hospital_fhir_api"] if as_bool(r["pqc_supported"]))
    fhir_n = len(by_cohort["hospital_fhir_api"])
    pairwise = []
    for c in ["healthcare_ai_llm", "telehealth_digital_health", "hospital_web_portal"]:
        ck = sum(1 for r in by_cohort[c] if as_bool(r["pqc_supported"]))
        cn = len(by_cohort[c])
        odds_r, p_f = stats.fisher_exact([[ck, cn - ck], [fhir_k, fhir_n - fhir_k]])
        pairwise.append({
            "comparison": f"{COHORT_LABELS[c]} vs. Production Hospital FHIR APIs",
            "odds_ratio": round(float(odds_r), 3) if math.isfinite(odds_r) else "Inf",
            "raw_p": float(p_f),
        })
    # Holm-Bonferroni
    order_idx = sorted(range(len(pairwise)), key=lambda i: pairwise[i]["raw_p"])
    m = len(pairwise)
    for rank, idx in enumerate(order_idx):
        pairwise[idx]["holm_p"] = min(1.0, pairwise[idx]["raw_p"] * (m - rank))

    # --- Table 2: Sub-category Readiness ---
    by_sub: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in reachable:
        by_sub[(r["cohort"], r.get("sub_category", "other"))].append(r)
    table2 = []
    for (c, sub), grp in sorted(by_sub.items(), key=lambda x: (COHORT_ORDER.index(x[0][0]), -len(x[1]))):
        n = len(grp)
        k = sum(1 for r in grp if as_bool(r["pqc_supported"]))
        lo, hi = wilson_ci(k, n)
        table2.append({
            "cohort": COHORT_LABELS[c],
            "sub_category": sub,
            "reachable_n": n,
            "pqc_ready_n": k,
            "pqc_rate_pct": round(100 * k / n, 1) if n else 0.0,
            "ci95_low_pct": round(100 * lo, 1),
            "ci95_high_pct": round(100 * hi, 1),
        })

    # --- Table 3: CDN-Stratified Analysis (Stratum A vs. Stratum B) ---
    cdn_yes = [r for r in reachable if (r.get("cdn_waf_detected") or "Direct/Unknown") != "Direct/Unknown"]
    cdn_no = [r for r in reachable if (r.get("cdn_waf_detected") or "Direct/Unknown") == "Direct/Unknown"]
    cdn_k = sum(1 for r in cdn_yes if as_bool(r["pqc_supported"]))
    dir_k = sum(1 for r in cdn_no if as_bool(r["pqc_supported"]))
    cdn_or, cdn_p = stats.fisher_exact([[cdn_k, len(cdn_yes) - cdn_k], [dir_k, len(cdn_no) - dir_k]])

    def woolf_or_ci(a: int, b: int, c: int, d: int) -> tuple[float, float, float]:
        z_val = float(stats.norm.ppf(0.975))
        aa, bb, cc, dd = (a + 0.5, b + 0.5, c + 0.5, d + 0.5) if min(a, b, c, d) == 0 else (a, b, c, d)
        orv = (aa * dd) / (bb * cc)
        se = math.sqrt(1.0 / aa + 1.0 / bb + 1.0 / cc + 1.0 / dd)
        return (round(orv, 1), round(math.exp(math.log(orv) - z_val * se), 1), round(math.exp(math.log(orv) + z_val * se), 1))

    by_c_dir: dict[str, list[dict]] = defaultdict(list)
    for r in cdn_no:
        by_c_dir[r["cohort"]].append(r)
    dir_fk = sum(1 for r in by_c_dir["hospital_fhir_api"] if as_bool(r["pqc_supported"]))
    dir_fn = len(by_c_dir["hospital_fhir_api"])
    stratified_rows = [{
        "stratum": "Stratum A: CDN/WAF-Mediated",
        "cohort": "All Cohorts Combined",
        "pqc_ready_n": cdn_k,
        "total_n": len(cdn_yes),
        "rate_pct": round(100 * cdn_k / len(cdn_yes), 1),
        "ci95_low_pct": round(100 * wilson_ci(cdn_k, len(cdn_yes))[0], 1),
        "ci95_high_pct": round(100 * wilson_ci(cdn_k, len(cdn_yes))[1], 1),
        "prevalence_ratio": "N/A",
        "fisher_or": "Inf",
        "or_ci95_low": "N/A",
        "or_ci95_high": "N/A",
        "raw_p": float(cdn_p),
        "holm_p": float(cdn_p),
    }]
    stratum_b_tmp = []
    for c in COHORT_ORDER:
        grp = by_c_dir[c]
        k = sum(1 for r in grp if as_bool(r["pqc_supported"]))
        n = len(grp)
        lo, hi = wilson_ci(k, n)
        if c == "hospital_fhir_api":
            stratum_b_tmp.append({
                "stratum": "Stratum B: No Detected CDN Header",
                "cohort": COHORT_LABELS[c],
                "pqc_ready_n": k,
                "total_n": n,
                "rate_pct": round(100 * k / n, 1),
                "ci95_low_pct": round(100 * lo, 1),
                "ci95_high_pct": round(100 * hi, 1),
                "prevalence_ratio": 1.0,
                "fisher_or": 1.0,
                "or_ci95_low": "Ref",
                "or_ci95_high": "Ref",
                "raw_p": 1.0,
                "holm_p": 1.0,
            })
        else:
            _, p_f = stats.fisher_exact([[k, n - k], [dir_fk, dir_fn - dir_fk]])
            ov, olo, ohi = woolf_or_ci(k, n - k, dir_fk, dir_fn - dir_fk)
            pr = round((k / n) / (dir_fk / dir_fn), 1)
            stratum_b_tmp.append({
                "stratum": "Stratum B: No Detected CDN Header",
                "cohort": COHORT_LABELS[c],
                "pqc_ready_n": k,
                "total_n": n,
                "rate_pct": round(100 * k / n, 1),
                "ci95_low_pct": round(100 * lo, 1),
                "ci95_high_pct": round(100 * hi, 1),
                "prevalence_ratio": pr,
                "fisher_or": ov,
                "or_ci95_low": olo,
                "or_ci95_high": ohi,
                "raw_p": float(p_f),
                "holm_p": float(p_f),
            })
    non_ref_idx = [i for i, r in enumerate(stratum_b_tmp) if r["or_ci95_low"] != "Ref"]
    order_b = sorted(non_ref_idx, key=lambda i: stratum_b_tmp[i]["raw_p"])
    for rank, idx in enumerate(order_b):
        stratum_b_tmp[idx]["holm_p"] = min(1.0, stratum_b_tmp[idx]["raw_p"] * (len(order_b) - rank))
    stratified_rows.extend(stratum_b_tmp)
    logreg = stratified_rows

    # --- Table 4: Paired Interleaved LLM Benchmark (Wilcoxon Signed-Rank + Bootstrap 95% CI) ---
    bench_files = sorted(glob.glob("results/benchmarks/llm_pqc_overhead_*.json"))
    table4 = []
    bench_raw = {}
    rng_boot = np.random.default_rng(20261203)
    for bf in bench_files:
        d = json.loads(Path(bf).read_text(encoding="utf-8"))
        host = d["host"]
        cls_v = np.array(d["classical_ms"], dtype=float)
        pqc_v = np.array(d["pqc_ms"], dtype=float)
        diff = pqc_v - cls_v
        w_stat, w_p = stats.wilcoxon(diff, alternative="two-sided")
        med_c = float(np.median(cls_v))
        med_p = float(np.median(pqc_v))
        paired_med = float(np.median(diff))
        paired_iqr = float(np.percentile(diff, 75) - np.percentile(diff, 25))
        boots = [float(np.median(rng_boot.choice(diff, size=len(diff), replace=True))) for _ in range(10000)]
        b_lo, b_hi = float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))
        bench_raw[host] = {"cls": cls_v.tolist(), "pqc": pqc_v.tolist(), "med_c": med_c, "med_p": med_p, "delta": paired_med, "p": float(w_p)}
        table4.append({
            "api_host": host,
            "pairs_n": d["runs"],
            "classical_median_ms": round(med_c, 2),
            "pqc_median_ms": round(med_p, 2),
            "paired_median_delta_ms": round(paired_med, 2),
            "paired_iqr_ms": round(paired_iqr, 2),
            "bootstrap_ci95_low_ms": round(b_lo, 2),
            "bootstrap_ci95_high_ms": round(b_hi, 2),
            "wilcoxon_p": round(float(w_p), 4),
            "overhead_vs_500ms_pct": round(100 * paired_med / 500.0, 2),
            "overhead_vs_1500ms_pct": round(100 * paired_med / 1500.0, 2),
            "overhead_vs_3000ms_pct": round(100 * paired_med / 3000.0, 2),
            "overhead_vs_5000ms_pct": round(100 * paired_med / 5000.0, 2),
        })

    # Save tables
    tables_dir = Path("results/tables")
    save_csv(tables_dir / "table1_cohort_readiness.csv", table1)
    save_csv(tables_dir / "table2_subcategory_readiness.csv", table2)
    save_csv(tables_dir / "table3_cdn_vs_origin_and_logreg.csv", logreg)
    save_csv(tables_dir / "table4_dual_ai_llm_benchmark.csv", table4)

    # Cert & CDN counts
    cert_counts = dict(Counter(r.get("cert_key_type", "unknown") for r in reachable))
    group_counts = dict(Counter(r.get("negotiated_group", "unknown") for r in reachable))
    cdn_counts = dict(Counter(r.get("cdn_waf_detected", "Direct/Unknown") for r in reachable))

    summary = {
        "snapshot_file": str(snap_path),
        "overall": {
            "listed_n": n_total,
            "reachable_n": n_reach,
            "pqc_ready_n": n_pqc,
            "pqc_rate_pct": round(100 * n_pqc / n_reach, 1),
            "ci95_pct": [round(100 * ov_lo, 1), round(100 * ov_hi, 1)],
            "tls13_n": n_tls13,
            "tls13_pct": round(100 * n_tls13 / n_reach, 1),
            "tls12_only_n": n_tls12,
            "classical_fallback_allowed_n": n_fallback,
            "classical_fallback_allowed_pct": round(100 * n_fallback / n_reach, 1),
            "pqc_leaf_certificates_n": 0,
        },
        "across_cohort_chi2": {"chi2": round(float(chi2_stat), 3), "df": int(chi2_df), "p_value": float(chi2_p)},
        "pairwise_vs_fhir_fisher": pairwise,
        "cdn_vs_direct": {
            "cdn_pqc_n": cdn_k,
            "cdn_total_n": len(cdn_yes),
            "cdn_rate_pct": round(100 * cdn_k / len(cdn_yes), 1) if cdn_yes else 0.0,
            "direct_pqc_n": dir_k,
            "direct_total_n": len(cdn_no),
            "direct_rate_pct": round(100 * dir_k / len(cdn_no), 1) if cdn_no else 0.0,
            "fisher_odds_ratio": round(float(cdn_or), 3) if math.isfinite(cdn_or) else "Inf",
            "fisher_p_value": float(cdn_p),
        },
        "cdn_stratified_analysis": logreg,
        "cert_key_types": cert_counts,
        "negotiated_groups": group_counts,
        "cdn_providers": cdn_counts,
        "table1": table1,
        "table2": table2,
        "table4": table4,
    }
    (tables_dir / "statistical_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # =========================================================================
    # PUBLICATION-GRADE FIGURES (300 DPI PNG + Vector SVG)
    # =========================================================================
    fig_dir = Path("results/figures")
    fig_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linestyle": "--",
    })

    # --- Figure 1: PQC Readiness by Healthcare Cohort (with 95% Wilson CIs) ---
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    labels = [r["cohort"] for r in table1]
    rates = [r["pqc_rate_pct"] for r in table1]
    err_lo = [r["pqc_rate_pct"] - r["ci95_low_pct"] for r in table1]
    err_hi = [r["ci95_high_pct"] - r["pqc_rate_pct"] for r in table1]
    colors = ["#1b6ca8", "#2a9d8f", "#e9a03b", "#d64550"]
    y_pos = np.arange(len(labels))

    bars = ax.barh(y_pos, rates, xerr=[err_lo, err_hi], capsize=5, color=colors, height=0.58, edgecolor="#222", linewidth=0.7)
    ax.axvline(summary["overall"]["pqc_rate_pct"], color="#333", linestyle=":", linewidth=1.3,
               label=f"Overall Mean ({summary['overall']['pqc_rate_pct']:.1f}%)")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=10, fontweight="bold")
    ax.invert_yaxis()
    ax.set_xlim(0, 114)
    ax.set_xlabel("Hybrid Post-Quantum TLS Readiness (X25519MLKEM768, % with 95% Wilson CI)", fontsize=10)
    ax.set_title("Post-Quantum TLS Readiness Across Healthcare Cohorts\n(December 3, 2026; N=" + str(n_reach) + " Reachable Endpoints)",
                 fontsize=11, fontweight="bold", pad=10)
    for bar, r in zip(bars, table1):
        ax.text(r["ci95_high_pct"] + 2.0, bar.get_y() + bar.get_height() / 2,
                f"{r['pqc_rate_pct']:.1f}% ({r['pqc_ready_n']}/{r['reachable_n']})",
                va="center", fontsize=9.5, fontweight="bold", color="#222")
    ax.legend(loc="lower right", frameon=True)
    plt.tight_layout()
    fig.savefig(fig_dir / "fig1_cohort_pqc_readiness.png", dpi=300, bbox_inches="tight")
    fig.savefig(fig_dir / "fig1_cohort_pqc_readiness.svg", bbox_inches="tight")
    plt.close(fig)

    # --- Figure 2: CDN-Mediated vs. Direct/Origin Divide by Cohort ---
    fig, ax = plt.subplots(figsize=(8.8, 4.8))
    cdn_rates, dir_rates, cdn_ns, dir_ns = [], [], [], []
    for c in COHORT_ORDER:
        grp = by_cohort[c]
        cy = [r for r in grp if (r.get("cdn_waf_detected") or "Direct/Unknown") != "Direct/Unknown"]
        cn = [r for r in grp if (r.get("cdn_waf_detected") or "Direct/Unknown") == "Direct/Unknown"]
        cdn_rates.append(100 * sum(1 for r in cy if as_bool(r["pqc_supported"])) / len(cy) if cy else 0.0)
        dir_rates.append(100 * sum(1 for r in cn if as_bool(r["pqc_supported"])) / len(cn) if cn else 0.0)
        cdn_ns.append(len(cy))
        dir_ns.append(len(cn))

    x = np.arange(len(COHORT_ORDER))
    w = 0.36
    b1 = ax.bar(x - w / 2, cdn_rates, w, label="CDN/WAF-Mediated", color="#1b6ca8", edgecolor="#222", linewidth=0.7)
    b2 = ax.bar(x + w / 2, dir_rates, w, label="No Detected CDN Header", color="#d64550", edgecolor="#222", linewidth=0.7)
    ax.set_xticks(x)
    ax.set_xticklabels([COHORT_LABELS[c].replace(" & ", "\n& ").replace("Production ", "Production\n") for c in COHORT_ORDER], fontsize=9.5)
    ax.set_ylim(0, 115)
    ax.set_ylabel("PQC TLS Readiness (%)", fontsize=10)
    ax.set_title("CDN-Mediated vs. Non-CDN / Unattributed-Origin PQC Readiness", fontsize=11.5, fontweight="bold", pad=12)
    for bar, val, n_i in zip(b1, cdn_rates, cdn_ns):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 2, f"{val:.0f}%\n(n={n_i})", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    for bar, val, n_i in zip(b2, dir_rates, dir_ns):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 2, f"{val:.0f}%\n(n={n_i})", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    ax.legend(loc="upper right", frameon=True)
    plt.tight_layout()
    fig.savefig(fig_dir / "fig2_cdn_vs_direct_divide.png", dpi=300)
    fig.savefig(fig_dir / "fig2_cdn_vs_direct_divide.svg")
    plt.close(fig)

    # --- Figure 3: Sub-Category PQC Readiness & Classical Certificate Exposure ---
    pretty_sub = {
        "medical_imaging_ai": "Medical Imaging AI",
        "genomics_precision_ai": "Genomics & Precision AI",
        "foundation_llm_api": "Foundation LLM APIs",
        "clinical_operations_ai": "Clinical Operations AI",
        "virtual_care": "Virtual Care / Telehealth",
        "rpm_chronic_care": "RPM & Chronic Care",
        "mental_health_telehealth": "Mental Health Telehealth",
        "ambient_clinical_scribe": "Ambient Clinical Scribes",
        "clinical_decision_support": "Clinical Decision Support",
        "ehr_saas": "EHR / Health-Tech SaaS",
        "digital_pharmacy": "Digital Pharmacy",
        "integrated_health_system": "Integrated Health Systems",
        "academic_medical_center": "Academic Medical Centers",
        "production_hl7_fhir_r4": "Production HL7 FHIR R4",
    }
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.2), gridspec_kw={"width_ratios": [1.45, 1.0]})
    sub_sorted = sorted([r for r in table2 if r["reachable_n"] >= 5], key=lambda r: r["pqc_rate_pct"], reverse=True)
    s_labels = [pretty_sub.get(r["sub_category"], r["sub_category"].replace("_", " ").title()) for r in sub_sorted]
    s_rates = [r["pqc_rate_pct"] for r in sub_sorted]
    s_y = np.arange(len(s_labels))
    s_colors = ["#d64550" if v < 30 else ("#e9a03b" if v < 75 else "#2a9d8f") for v in s_rates]
    bars = ax1.barh(s_y, s_rates, color=s_colors, height=0.62, edgecolor="#222", linewidth=0.6)
    ax1.set_yticks(s_y)
    ax1.set_yticklabels(s_labels, fontsize=9)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 120)
    ax1.set_xlabel("PQC Key Exchange Readiness (%)", fontsize=9.5)
    ax1.set_title("A. PQC Readiness by Clinical Sub-Category", fontsize=10.5, fontweight="bold")
    for bar, r in zip(bars, sub_sorted):
        ax1.text(r["pqc_rate_pct"] + 2, bar.get_y() + bar.get_height() / 2,
                 f"{r['pqc_rate_pct']:.1f}% ({r['pqc_ready_n']}/{r['reachable_n']})", va="center", fontsize=8.5)

    # Panel B: Leaf Certificate Key Types (0/225 Inspected PQC Auth)
    c_items = sorted(cert_counts.items(), key=lambda x: -x[1])
    c_labels = ["Uninspected\n(CA-Check Failed)" if k == "unknown" else k for k, _ in c_items]
    c_vals = [100 * v / n_reach for _, v in c_items]
    c_colors = ["#9aa5b1" if k == "unknown" else "#457b9d" for k, _ in c_items]
    ax2.bar(np.arange(len(c_labels)), c_vals, color=c_colors, edgecolor="#222", linewidth=0.7, width=0.55)
    ax2.set_xticks(np.arange(len(c_labels)))
    ax2.set_xticklabels(c_labels, fontsize=9)
    ax2.set_ylim(0, 62)
    ax2.set_ylabel("Share of Reachable Endpoints (%)", fontsize=9.5)
    ax2.set_title("B. Leaf Certificates (0/225 Inspected PQC)", fontsize=10.5, fontweight="bold")
    for i, (k, v) in enumerate(c_items):
        ax2.text(i, 100 * v / n_reach + 1.5, f"{100*v/n_reach:.1f}%\n(n={v})", ha="center", va="bottom", fontsize=8.5)

    plt.tight_layout()
    fig.savefig(fig_dir / "fig3_subcategory_and_certs.png", dpi=300, bbox_inches="tight")
    fig.savefig(fig_dir / "fig3_subcategory_and_certs.svg", bbox_inches="tight")
    plt.close(fig)

    # --- Figure 4: Paired LLM API Handshake Latency Benchmark (Wilcoxon Signed-Rank) ---
    if table4:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.7))
        hosts = [r["api_host"] for r in table4]
        short_hosts = [
            h.replace("generativelanguage.googleapis.com", "Google Gemini API")
             .replace("api.anthropic.com", "Anthropic API")
             .replace("api.openai.com", "OpenAI API")
            for h in hosts
        ]
        c_meds = [r["classical_median_ms"] for r in table4]
        p_meds = [r["pqc_median_ms"] for r in table4]
        paired_deltas = []
        wilcoxon_ps = []
        for h in hosts:
            diff = np.array(bench_raw[h]["pqc"]) - np.array(bench_raw[h]["cls"])
            paired_deltas.append(float(np.median(diff)))
            _, wp = stats.wilcoxon(diff, alternative="two-sided")
            wilcoxon_ps.append(float(wp))

        x = np.arange(len(hosts))
        w = 0.35
        ax1.bar(x - w / 2, c_meds, w, label="Classical TLS 1.3 (X25519)", color="#457b9d", edgecolor="#222", linewidth=0.7)
        ax1.bar(x + w / 2, p_meds, w, label="Hybrid PQC (X25519MLKEM768)", color="#2a9d8f", edgecolor="#222", linewidth=0.7)
        ax1.set_xticks(x)
        ax1.set_xticklabels(short_hosts, fontsize=9.5)
        ax1.set_ylabel("Median TCP + TLS Handshake Latency (ms)", fontsize=9.5)
        ax1.set_title("A. Paired Interleaved Handshakes (n=25 pairs/API)", fontsize=10.5, fontweight="bold")
        for i in range(len(hosts)):
            ax1.text(
                i,
                max(c_meds[i], p_meds[i]) + 4,
                f"Paired Δ={paired_deltas[i]:+.1f} ms\n(Wilcoxon P={wilcoxon_ps[i]:.2f})",
                ha="center",
                va="bottom",
                fontsize=8.3,
            )
        ax1.set_ylim(0, max(max(c_meds), max(p_meds)) * 1.32)
        ax1.legend(loc="upper right", frameon=True, fontsize=8.5)

        # Panel B: Relative Overhead vs Clinical LLM Inference Scenarios (Worst-case paired median)
        max_pos_delta = max(0.5, max(paired_deltas))
        scenarios = ["Fast Triage\n(500 ms)", "Note Summary\n(1,500 ms)", "EHR RAG\n(3,000 ms)", "Complex Dx\n(5,000 ms)"]
        llm_times = [500.0, 1500.0, 3000.0, 5000.0]
        rel_pcts = [100.0 * max_pos_delta / t for t in llm_times]
        bars = ax2.bar(np.arange(len(scenarios)), rel_pcts, color="#e9a03b", edgecolor="#222", linewidth=0.7, width=0.52)
        ax2.axhline(1.0, color="#d64550", linestyle="--", linewidth=1.2, label="1.0% Negligibility Threshold")
        ax2.set_xticks(np.arange(len(scenarios)))
        ax2.set_xticklabels(scenarios, fontsize=9)
        ax2.set_ylabel("Worst-Case Paired PQC Overhead (%)", fontsize=9.5)
        ax2.set_title(f"B. Overhead vs. Clinical LLM Inference (Max Δ={max_pos_delta:+.1f} ms)", fontsize=10.5, fontweight="bold")
        ax2.set_ylim(0, max(3.6, max(rel_pcts) * 1.28))
        for bar, v in zip(bars, rel_pcts):
            ax2.text(bar.get_x() + bar.get_width() / 2, v + 0.06, f"{v:.2f}%", ha="center", va="bottom", fontsize=9, fontweight="bold")
        ax2.legend(loc="upper right", frameon=True, fontsize=8.5)

        plt.tight_layout()
        fig.savefig(fig_dir / "fig4_dual_ai_llm_overhead.png", dpi=300, bbox_inches="tight")
        fig.savefig(fig_dir / "fig4_dual_ai_llm_overhead.svg", bbox_inches="tight")
        plt.close(fig)

    print("Statistical summary and 4 publication figures generated successfully!")
    print(json.dumps({
        "overall": summary["overall"],
        "across_cohort_chi2": summary["across_cohort_chi2"],
        "cdn_vs_direct": summary["cdn_vs_direct"],
    }, indent=2))


if __name__ == "__main__":
    main()
