"""
Generate two clean, minimalist academic schematic figures for the MethodsX manuscript:
1. fig_method_architecture.{png,svg}: OpenSSL 3.5.7 ctypes bridge + 3-probe sequence
2. fig_cdn_visibility.{png,svg}: CDN edge vs. hospital origin visibility boundary (Stratum A vs. B)
"""

from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT_DIR = Path(__file__).resolve().parent.parent / "results" / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Clean academic typography & muted palette
plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.edgecolor"] = "#CBD5E1"

INK = "#0F172A"
MUTED = "#475569"
BORDER = "#334155"
LIGHT_BORDER = "#94A3B8"
BG_BOX = "#F8FAFC"
BG_BLUE = "#EFF6FF"
BLUE = "#1D4ED8"
BG_TEAL = "#F0FDFA"
TEAL = "#0F766E"
BG_ROSE = "#FFF1F2"
ROSE = "#BE123C"
BG_AMBER = "#FFFBEB"
AMBER = "#B45309"


def draw_box(ax, x, y, w, h, title, body="", fc=BG_BOX, ec=BORDER, title_color=INK,
             title_size=9.5, body_size=8.0, lw=1.1, radius=0.015, align="center"):
    box = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.0,rounding_size={radius}",
        facecolor=fc, edgecolor=ec, linewidth=lw, zorder=2
    )
    ax.add_patch(box)
    if body:
        if align == "center":
            ax.text(x + w / 2, y + h * 0.68, title, ha="center", va="center",
                    fontsize=title_size, fontweight="bold", color=title_color, zorder=3)
            ax.text(x + w / 2, y + h * 0.30, body, ha="center", va="center",
                    fontsize=body_size, color=MUTED, linespacing=1.3, zorder=3)
        else:
            ax.text(x + 0.015, y + h * 0.70, title, ha="left", va="center",
                    fontsize=title_size, fontweight="bold", color=title_color, zorder=3)
            ax.text(x + 0.015, y + h * 0.28, body, ha="left", va="center",
                    fontsize=body_size, color=MUTED, linespacing=1.25, zorder=3)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center",
                fontsize=title_size, fontweight="bold", color=title_color, zorder=3)


def draw_arrow(ax, x1, y1, x2, y2, color=BORDER, lw=1.3, ls="-", label="", label_dy=0.025, label_color=None):
    arr = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle="-|>,head_length=5.5,head_width=3.2",
        color=color, linewidth=lw, linestyle=ls, zorder=4
    )
    ax.add_patch(arr)
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + label_dy, label,
                ha="center", va="bottom", fontsize=7.8, fontweight="bold",
                color=label_color or color, zorder=5)


def make_method_architecture():
    fig, ax = plt.subplots(figsize=(10.5, 5.4), dpi=300)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.patch.set_facecolor("white")

    # ---- Panel A: Native Python -> OpenSSL 3.5.7 ctypes bridge ----
    ax.text(0.02, 0.96, "A. Native Python 3.14 to OpenSSL 3.5.7 Bridge (Stage 2)",
            fontsize=10.5, fontweight="bold", color=INK, va="top")

    # Subtle panel frame
    panel_a = FancyBboxPatch((0.02, 0.56), 0.96, 0.36, boxstyle="round,pad=0,rounding_size=0.012",
                             facecolor="#FFFFFF", edgecolor="#CBD5E1", linewidth=0.9, zorder=1)
    ax.add_patch(panel_a)

    draw_box(ax, 0.045, 0.74, 0.23, 0.14,
             "Python 3.14 Script",
             "Standard library only\n(socket, ctypes, ssl)",
             fc=BG_BOX, ec=BORDER, title_size=9.2, body_size=7.8)
    draw_box(ax, 0.36, 0.74, 0.23, 0.14,
             "ctypes FFI Bridge",
             "Dynamic loader: libssl-3\n(Windows / Linux / macOS)",
             fc=BG_BLUE, ec=BLUE, title_color=BLUE, title_size=9.2, body_size=7.8)
    draw_box(ax, 0.675, 0.74, 0.28, 0.14,
             "OpenSSL 3.5.7 (libssl-3)",
             "Native TLS 1.3 + FIPS 203\n(X25519MLKEM768)",
             fc=BG_TEAL, ec=TEAL, title_color=TEAL, title_size=9.2, body_size=7.8)

    draw_arrow(ax, 0.275, 0.81, 0.36, 0.81, color=BORDER)
    draw_arrow(ax, 0.59, 0.81, 0.675, 0.81, color=BLUE)

    # Three OpenSSL control calls beneath
    ax.text(0.045, 0.695, "Key OpenSSL C control calls exposed via ctypes:",
            fontsize=8.0, color=MUTED, fontweight="bold", va="center")
    draw_box(ax, 0.045, 0.585, 0.29, 0.088,
             "SSL_ctrl (code 55)", "Set TLS SNI hostname",
             fc="#FFFFFF", ec=LIGHT_BORDER, title_size=8.3, body_size=7.6, lw=0.9, radius=0.01)
    draw_box(ax, 0.355, 0.585, 0.29, 0.088,
             "SSL_CTX_ctrl (code 92)", "Configure offered key-exchange groups",
             fc="#FFFFFF", ec=LIGHT_BORDER, title_size=8.3, body_size=7.6, lw=0.9, radius=0.01)
    draw_box(ax, 0.665, 0.585, 0.29, 0.088,
             "SSL_ctrl (code 134)", "Read server-selected TLS 1.3 group",
             fc="#FFFFFF", ec=LIGHT_BORDER, title_size=8.3, body_size=7.6, lw=0.9, radius=0.01)

    # ---- Panel B: Three-Probe Non-Invasive Host Sequence ----
    ax.text(0.02, 0.515, "B. Non-Invasive Three-Probe Host Audit Sequence (Stage 3; 16 workers, 8 s timeout)",
            fontsize=10.5, fontweight="bold", color=INK, va="top")

    panel_b = FancyBboxPatch((0.02, 0.04), 0.96, 0.435, boxstyle="round,pad=0,rounding_size=0.012",
                             facecolor="#FFFFFF", edgecolor="#CBD5E1", linewidth=0.9, zorder=1)
    ax.add_patch(panel_b)

    # Left: Scanner column; Right: Target Host column
    draw_box(ax, 0.045, 0.08, 0.14, 0.355,
             "Audit\nScanner\n(TCP 443)",
             "Read-only;\nno login,\nno PHI",
             fc=BG_BOX, ec=BORDER, title_size=8.8, body_size=7.5)
    draw_box(ax, 0.815, 0.08, 0.14, 0.355,
             "Target\nHealthcare\nEndpoint",
             "FHIR API,\nAI, Telehealth,\nor Portal",
             fc=BG_BOX, ec=BORDER, title_size=8.8, body_size=7.5)

    # Probe 1 row
    draw_box(ax, 0.225, 0.34, 0.55, 0.095,
             "Probe 1: Hybrid Post-Quantum Offer (SSL_VERIFY_NONE)",
             "Offers X25519MLKEM768 + fallbacks; records TLS version, chosen group, cipher, and handshake time",
             fc=BG_TEAL, ec=TEAL, title_color=TEAL, title_size=8.5, body_size=7.4, lw=1.0, radius=0.01, align="left")
    draw_arrow(ax, 0.185, 0.388, 0.225, 0.388, color=TEAL, lw=1.2)
    draw_arrow(ax, 0.775, 0.388, 0.815, 0.388, color=TEAL, lw=1.2)

    # Probe 2 row
    draw_box(ax, 0.225, 0.21, 0.55, 0.095,
             "Probe 2: Classical-Only Fallback Check (if Probe 1 succeeds)",
             "Offers classical groups only (X25519 : P-256 : P-384); verifies backward compatibility",
             fc=BG_BLUE, ec=BLUE, title_color=BLUE, title_size=8.5, body_size=7.4, lw=1.0, radius=0.01, align="left")
    draw_arrow(ax, 0.185, 0.258, 0.225, 0.258, color=BLUE, lw=1.2)
    draw_arrow(ax, 0.775, 0.258, 0.815, 0.258, color=BLUE, lw=1.2)

    # Probe 3 row
    draw_box(ax, 0.225, 0.08, 0.55, 0.095,
             "Probe 3: Strict-CA HTTP HEAD / Inspection",
             "Reads 12 CDN headers (cf-ray, x-amz-cf-id, etc.) and leaf-certificate key OID (RSA / ECDSA / PQC)",
             fc=BG_AMBER, ec=AMBER, title_color=AMBER, title_size=8.5, body_size=7.3, lw=1.0, radius=0.01, align="left")
    draw_arrow(ax, 0.185, 0.128, 0.225, 0.128, color=AMBER, lw=1.2)
    draw_arrow(ax, 0.775, 0.128, 0.815, 0.128, color=AMBER, lw=1.2)

    plt.tight_layout(pad=0.3)
    for ext in ("png", "svg"):
        fig.savefig(OUT_DIR / f"fig_method_architecture.{ext}", dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def make_cdn_visibility():
    fig, ax = plt.subplots(figsize=(10.2, 3.6), dpi=300)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.patch.set_facecolor("white")

    # ---- Stratum A: CDN-mediated ----
    ax.text(0.02, 0.95, "Stratum A: CDN-Mediated Endpoints (n = 131; 100.0% PQC observed at edge)",
            fontsize=9.8, fontweight="bold", color=TEAL, va="top")

    frame_a = FancyBboxPatch((0.02, 0.54), 0.96, 0.35, boxstyle="round,pad=0,rounding_size=0.015",
                             facecolor="#FFFFFF", edgecolor="#CBD5E1", linewidth=0.9, zorder=1)
    ax.add_patch(frame_a)

    draw_box(ax, 0.045, 0.61, 0.18, 0.21,
             "Audit Scanner", "External client\n(TCP 443)",
             fc=BG_BOX, ec=BORDER, title_size=9.0, body_size=7.7)
    draw_box(ax, 0.405, 0.61, 0.20, 0.21,
             "CDN Edge Proxy", "Cloudflare, CloudFront,\nAkamai, Azure, etc.",
             fc=BG_TEAL, ec=TEAL, title_color=TEAL, title_size=9.0, body_size=7.7)
    draw_box(ax, 0.775, 0.61, 0.18, 0.21,
             "Hospital / Vendor\nOrigin Server", "Backend TLS\nunobserved",
             fc="#F1F5F9", ec=LIGHT_BORDER, title_color=MUTED, title_size=8.6, body_size=7.6)

    draw_arrow(ax, 0.225, 0.715, 0.405, 0.715, color=TEAL, lw=2.0, ls="-",
               label="Observed by scan\n(X25519MLKEM768)", label_dy=0.025, label_color=TEAL)
    draw_arrow(ax, 0.605, 0.715, 0.775, 0.715, color=LIGHT_BORDER, lw=1.8, ls="--",
               label="Not seen by scan\n(Origin TLS unknown ?)", label_dy=0.025, label_color=MUTED)

    # ---- Stratum B: Direct / No CDN detected ----
    ax.text(0.02, 0.45, "Stratum B: Direct / No CDN Header Detected (n = 187; 20.3% PQC overall, 1.5% for FHIR)",
            fontsize=9.8, fontweight="bold", color=ROSE, va="top")

    frame_b = FancyBboxPatch((0.02, 0.04), 0.96, 0.35, boxstyle="round,pad=0,rounding_size=0.015",
                             facecolor="#FFFFFF", edgecolor="#CBD5E1", linewidth=0.9, zorder=1)
    ax.add_patch(frame_b)

    draw_box(ax, 0.045, 0.11, 0.18, 0.21,
             "Audit Scanner", "External client\n(TCP 443)",
             fc=BG_BOX, ec=BORDER, title_size=9.0, body_size=7.7)
    draw_box(ax, 0.715, 0.11, 0.24, 0.21,
             "Hospital / Endpoint\nOrigin Server", "79.7% of FHIR APIs\nlimited to TLS 1.2",
             fc=BG_ROSE, ec=ROSE, title_color=ROSE, title_size=8.8, body_size=7.7)

    draw_arrow(ax, 0.225, 0.215, 0.715, 0.215, color=ROSE, lw=2.0, ls="-",
               label="Direct TLS handshake observed (no intermediate CDN header detected)",
               label_dy=0.03, label_color=ROSE)

    plt.tight_layout(pad=0.3)
    for ext in ("png", "svg"):
        fig.savefig(OUT_DIR / f"fig_cdn_visibility.{ext}", dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    make_method_architecture()
    make_cdn_visibility()
    print("Generated fig_method_architecture and fig_cdn_visibility in", OUT_DIR)
