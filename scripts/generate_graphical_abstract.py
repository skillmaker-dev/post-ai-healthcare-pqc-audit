"""
Generates a clean, minimalist academic Graphical Abstract (classic journal flowchart style)
for Elsevier MethodsX: white background, thin crisp borders, muted palette, generous whitespace,
and zero text overflow.

Output:
  - results/figures/graphical_abstract_methodsx.png (300 DPI)
  - results/figures/graphical_abstract_methodsx.svg (vector)
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyArrowPatch
from pathlib import Path


def draw_stage(ax, x, y, w, h, title, items, accent_color):
    # Main clean white box with crisp thin border
    ax.add_patch(Rectangle((x, y), w, h, facecolor="#ffffff", edgecolor="#333333", linewidth=1.1, zorder=2))
    # Subtle top header band
    hh = 0.14
    ax.add_patch(Rectangle((x, y + h - hh), w, hh, facecolor=accent_color, edgecolor="#333333", linewidth=1.1, zorder=3))
    ax.text(
        x + w / 2, y + h - hh / 2, title,
        color="#111111", fontsize=9.8, fontweight="bold", ha="center", va="center", zorder=4
    )

    # Clean, evenly spaced bullet items with generous padding
    top_y = y + h - hh - 0.075
    step_y = (h - hh - 0.12) / max(len(items), 1)
    for idx, (bold_part, rest_part) in enumerate(items):
        cy = top_y - idx * step_y
        if bold_part:
            ax.text(x + 0.016, cy, f"• {bold_part}", fontsize=8.8, fontweight="bold", color="#111111", ha="left", va="top", zorder=4)
            if rest_part:
                ax.text(x + 0.028, cy - 0.052, rest_part, fontsize=7.8, color="#444444", ha="left", va="top", zorder=4)
        else:
            ax.text(x + 0.018, cy, f"• {rest_part}", fontsize=8.8, color="#222222", ha="left", va="top", zorder=4)


def main():
    plt.rcParams.update({"font.family": "DejaVu Sans"})

    fig, ax = plt.subplots(figsize=(12.6, 4.4), facecolor="#ffffff")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # Simple academic title
    ax.text(
        0.5, 0.935,
        "Clinical Post-Quantum TLS Auditing and Paired Latency Protocol (OpenSSL 3.5.7)",
        fontsize=12.0, fontweight="bold", color="#111111", ha="center", va="center"
    )

    y0, h0 = 0.14, 0.71
    w = 0.295

    draw_stage(
        ax, 0.020, y0, w, h0,
        "1. Four-Cohort Sampling (N = 380)",
        [
            ("Hospital FHIR R4 APIs (n = 200)", "Epic public R4 directory (seed 20261203)"),
            ("Healthcare AI & LLMs (n = 75)", "Foundation APIs, scribes, imaging, genomics"),
            ("Telehealth Services (n = 65)", "Virtual care, mental health, RPM, EHR SaaS"),
            ("Hospital Web Portals (n = 40)", "Academic & health-system public sites"),
        ],
        accent_color="#e8eef5"
    )

    draw_stage(
        ax, 0.352, y0, w, h0,
        "2. OpenSSL 3.5.7 Probing",
        [
            ("Probe 1: Hybrid PQC Offer", "X25519MLKEM768 + classical fallback (8 s)"),
            ("Probe 2: Classical Fallback", "X25519, P-256, P-384 compatibility check"),
            ("Probe 3: CDN & Leaf Certs", "12 HTTP HEAD headers + DER OID scan"),
            ("Paired Latency Benchmark", "n = 25 alternating pairs/API (Wilcoxon)"),
        ],
        accent_color="#e7f3ef"
    )

    draw_stage(
        ax, 0.685, y0, w, h0,
        "3. Method Validation (N = 318)",
        [
            ("Cohort Gap (χ² = 229.5, P < 0.001)", "AI 93.3% | Telehealth 93.8% | FHIR 5.1%"),
            ("CDN vs. Non-CDN (P < 0.001)", "CDN 100.0% (131/131) vs. Non-CDN 20.3%"),
            ("Legacy TLS & Certificates", "79.7% FHIR on TLS 1.2 | 0/225 PQC certs"),
            ("Paired LLM Handshake Latency", "No significant penalty (Wilcoxon P >= 0.49)"),
        ],
        accent_color="#f7ecec"
    )

    # Simple clean black arrows
    for x_start, x_end in [(0.320, 0.347), (0.652, 0.680)]:
        arr = FancyArrowPatch(
            (x_start, y0 + h0 * 0.48), (x_end, y0 + h0 * 0.48),
            arrowstyle="-|>,head_length=6,head_width=4",
            color="#222222", linewidth=1.6, zorder=5
        )
        ax.add_patch(arr)

    # Clean understated caption footer
    ax.text(
        0.5, 0.055,
        "Workflow: build_dataset.py  →  openssl_pqc_probe.py & scan_pqc_tls.py  →  benchmark_llm_pqc_overhead.py  →  generate_paper_results.py",
        fontsize=8.3, color="#444444", ha="center", va="center"
    )

    out_dir = Path("results/figures")
    out_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_dir / "graphical_abstract_methodsx.png", dpi=300, bbox_inches="tight", pad_inches=0.10)
    fig.savefig(out_dir / "graphical_abstract_methodsx.svg", bbox_inches="tight", pad_inches=0.10)
    plt.close(fig)
    print("Generated clean minimalist graphical_abstract_methodsx.png and .svg")


if __name__ == "__main__":
    main()
