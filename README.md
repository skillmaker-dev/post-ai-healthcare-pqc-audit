# OpenSSL 3.5+ Clinical Post-Quantum TLS Auditing Protocol

Reproducible, non-invasive Python 3.14 + OpenSSL 3.5+ (`libssl-3` via `ctypes`) protocol for auditing hybrid post-quantum TLS (`X25519MLKEM768`, NIST FIPS 203) readiness, CDN-vs-origin separation, leaf-certificate key types, and paired handshake latency across clinical interoperability and healthcare AI endpoints.

**Live Aggregated Weekly Tracker:** https://skillmaker-dev.github.io/post-ai-healthcare-pqc-audit/

## Repository Structure

```text
post-ai-healthcare-pqc-audit/
├── data/
│   └── endpoints_full.csv                  # Archived Dec 3, 2026 380-endpoint register (seed 20261203)
├── scripts/
│   ├── build_dataset.py                    # Deterministic 4-cohort sampling (Epic public R4 directory)
│   ├── openssl_pqc_probe.py                # Native OpenSSL 3.5+ ctypes bridge (SNI, group list, negotiated group)
│   ├── scan_pqc_tls.py                     # Non-invasive 3-probe host auditor
│   ├── benchmark_llm_pqc_overhead.py       # Paired alternating X25519 vs. X25519MLKEM768 latency benchmark
│   ├── analyze_snapshots.py                # Cross-sectional & longitudinal exact McNemar T0-vs-T1 comparison
│   ├── generate_paper_results.py           # Statistical summary JSON, CSV tables, and empirical figures
│   ├── generate_graphical_abstract.py      # Minimalist 3-phase workflow overview figure
│   ├── generate_method_schematics.py       # Technical architecture & CDN visibility schematics
│   └── update_dashboard_history.py         # Aggregates snapshot CSVs into docs/data/history.json
├── results/
│   ├── tables/                             # Aggregated cohort, sub-category, CDN-stratified, & latency tables
│   ├── benchmarks/                         # Paired alternating LLM API handshake latency runs
│   └── figures/                            # Publication figures (300 DPI PNG + SVG)
├── docs/
│   ├── index.html                          # Static aggregated longitudinal tracker (GitHub Pages)
│   └── data/history.json                   # Cohort-level totals over time (no per-host logs)
└── .github/workflows/
    └── weekly_audit.yml                    # Automated weekly audit updating docs/data/history.json
```

## Requirements

- **Probing & benchmarking scripts:** Python 3.14+ (bundled with OpenSSL 3.5+), standard library only.
- **Statistical analysis & figures:** `numpy`, `scipy`, `matplotlib`.

## Reproducing the Protocol

```bash
# 1. Run the 380-endpoint non-invasive audit on the archived register
python scripts/scan_pqc_tls.py --input data/endpoints_full.csv --label T0_full_dec2026 --workers 16 --timeout 8.0

# 2. Run the paired alternating handshake latency benchmark (n = 25 pairs per API)
python scripts/benchmark_llm_pqc_overhead.py --host api.anthropic.com --runs 25
python scripts/benchmark_llm_pqc_overhead.py --host api.openai.com --runs 25
python scripts/benchmark_llm_pqc_overhead.py --host generativelanguage.googleapis.com --runs 25

# 3. Generate aggregated statistical tables and figures
python scripts/generate_paper_results.py

# 4. Optional: compare two snapshots longitudinally (exact two-sided McNemar test)
python scripts/analyze_snapshots.py --t0 results/snapshots/<T0.csv> --t1 results/snapshots/<T1.csv>
```

## Responsible Measurement Notice

This protocol performs read-only TLS handshakes and HTTP `HEAD /` requests against publicly accessible endpoints, with no authentication, no vulnerability scanning, and no Protected Health Information (PHI). The public longitudinal tracker (`docs/index.html`) publishes aggregated cohort-level statistics only; raw per-host snapshot files are excluded from this repository.

## License

MIT License. See [LICENSE](LICENSE).
