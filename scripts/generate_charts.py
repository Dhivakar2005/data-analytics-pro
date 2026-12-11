"""Module 9: Intelligent Chart Selection, Rendering (Matplotlib or Pillow Fallback) & Validation."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, load_settings, safe_json_dump, sanitize_filename, to_json_safe
from exploratory_analysis import _filter_analytical_columns
from inspect_dataset import ingest_file


def _get_font(size: int = 14) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for fname in ("arial.ttf", "DejaVuSans.ttf", "seguiemj.ttf"):
        try:
            return ImageFont.truetype(fname, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _pil_canvas(title: str, subtitle: str, width: int = 900, height: int = 540) -> tuple[Image.Image, ImageDraw.ImageDraw, dict[str, int]]:
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    f_title = _get_font(20)
    f_sub = _get_font(13)
    draw.text((40, 18), title[:78], fill=(20, 30, 50), font=f_title)
    draw.text((40, 46), subtitle[:98], fill=(90, 100, 115), font=f_sub)
    box = {"left": 110, "right": width - 45, "top": 82, "bottom": height - 70}
    draw.rectangle([box["left"], box["top"], box["right"], box["bottom"]], outline=(210, 215, 225), width=1)
    return img, draw, box


def _pil_bar_chart(labels: list[str], values: list[float], title: str, subtitle: str, xlabel: str, out_path: Path) -> None:
    img, draw, box = _pil_canvas(title, subtitle)
    f_lbl = _get_font(12)
    left, right, top, bottom = box["left"] + 90, box["right"] - 20, box["top"] + 15, box["bottom"] - 25
    n = max(len(labels), 1)
    max_val = max(max((abs(v) for v in values), default=1.0), 1e-9)
    row_h = max(14, int((bottom - top) / n))
    bar_h = max(8, int(row_h * 0.62))

    # Zero axis
    draw.line([(left, top), (left, bottom)], fill=(120, 130, 145), width=2)
    for i, (lbl, val) in enumerate(zip(labels, values)):
        y0 = top + i * row_h + (row_h - bar_h) // 2
        y1 = y0 + bar_h
        bar_w = int((max(val, 0.0) / max_val) * (right - left - 60))
        draw.rectangle([left, y0, left + bar_w, y1], fill=(37, 99, 235))
        draw.text((22, y0 + 2), str(lbl)[:22], fill=(40, 45, 55), font=f_lbl)
        draw.text((left + bar_w + 6, y0 + 2), f"{val:,.2f}" if isinstance(val, float) and not val.is_integer() else f"{int(val):,}", fill=(30, 35, 45), font=f_lbl)
    draw.text((left, box["bottom"] + 12), xlabel, fill=(70, 80, 95), font=f_lbl)
    img.save(out_path, format="PNG")


def _pil_histogram(vals: np.ndarray, title: str, subtitle: str, xlabel: str, out_path: Path, bins: int = 15) -> list[int]:
    counts, edges = np.histogram(vals, bins=min(bins, max(5, int(math.sqrt(len(vals))))))
    img, draw, box = _pil_canvas(title, subtitle)
    f_lbl = _get_font(11)
    left, right, top, bottom = box["left"], box["right"] - 20, box["top"] + 15, box["bottom"] - 10
    max_c = max(int(counts.max()), 1)
    bw = max(4, (right - left) // len(counts))
    for i, cnt in enumerate(counts):
        x0 = left + i * bw + 2
        x1 = x0 + bw - 4
        bh = int((cnt / max_c) * (bottom - top - 20))
        draw.rectangle([x0, bottom - bh, x1, bottom], fill=(16, 185, 129))
    draw.line([(left, bottom), (right, bottom)], fill=(100, 110, 125), width=2)
    draw.text((left, bottom + 8), f"{edges[0]:,.2f}", fill=(70, 80, 95), font=f_lbl)
    draw.text((right - 70, bottom + 8), f"{edges[-1]:,.2f}", fill=(70, 80, 95), font=f_lbl)
    draw.text(((left + right) // 2 - 40, bottom + 24), xlabel, fill=(50, 60, 75), font=f_lbl)
    img.save(out_path, format="PNG")
    return [int(c) for c in counts]


def _pil_line_chart(x_labels: list[str], y_vals: list[float], title: str, subtitle: str, ylabel: str, out_path: Path) -> None:
    img, draw, box = _pil_canvas(title, subtitle)
    f_lbl = _get_font(11)
    left, right, top, bottom = box["left"], box["right"] - 20, box["top"] + 20, box["bottom"] - 15
    y_min, y_max = min(y_vals), max(y_vals)
    span = (y_max - y_min) if y_max > y_min else 1.0
    n = len(y_vals)
    pts = []
    for i, yv in enumerate(y_vals):
        px = left + int((i / max(n - 1, 1)) * (right - left))
        py = bottom - int(((yv - y_min) / span) * (bottom - top))
        pts.append((px, py))
    if len(pts) >= 2:
        draw.line(pts, fill=(37, 99, 235), width=3)
    for px, py in pts:
        draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(29, 78, 216))
    draw.text((20, top), f"{y_max:,.1f}", fill=(70, 80, 95), font=f_lbl)
    draw.text((20, bottom - 12), f"{y_min:,.1f}", fill=(70, 80, 95), font=f_lbl)
    draw.text((20, (top + bottom) // 2), ylabel[:14], fill=(50, 60, 75), font=f_lbl)
    if x_labels:
        draw.text((left, bottom + 10), str(x_labels[0])[:16], fill=(70, 80, 95), font=f_lbl)
        draw.text((right - 90, bottom + 10), str(x_labels[-1])[:16], fill=(70, 80, 95), font=f_lbl)
    img.save(out_path, format="PNG")


def _pil_scatter_chart(x: np.ndarray, y: np.ndarray, title: str, subtitle: str, xlabel: str, ylabel: str, out_path: Path) -> None:
    img, draw, box = _pil_canvas(title, subtitle)
    f_lbl = _get_font(11)
    left, right, top, bottom = box["left"], box["right"] - 20, box["top"] + 20, box["bottom"] - 15
    xmin, xmax = float(np.min(x)), float(np.max(x))
    ymin, ymax = float(np.min(y)), float(np.max(y))
    xspan = (xmax - xmin) if xmax > xmin else 1.0
    yspan = (ymax - ymin) if ymax > ymin else 1.0
    for xv, yv in zip(x[:1500], y[:1500]):
        px = left + int(((float(xv) - xmin) / xspan) * (right - left))
        py = bottom - int(((float(yv) - ymin) / yspan) * (bottom - top))
        draw.ellipse([px - 3, py - 3, px + 3, py + 3], fill=(99, 102, 241))
    draw.text((left, bottom + 12), f"{xlabel} [{xmin:.2f} .. {xmax:.2f}]", fill=(60, 70, 85), font=f_lbl)
    draw.text((15, (top + bottom) // 2), ylabel[:14], fill=(60, 70, 85), font=f_lbl)
    img.save(out_path, format="PNG")


def _pil_heatmap(corr_df: pd.DataFrame, title: str, subtitle: str, out_path: Path) -> None:
    img, draw, box = _pil_canvas(title, subtitle)
    f_lbl = _get_font(11)
    cols = list(corr_df.columns)
    k = len(cols)
    left, top = box["left"] + 40, box["top"] + 30
    cell = min(58, (box["right"] - left - 20) // max(k, 1), (box["bottom"] - top - 20) // max(k, 1))
    for i in range(k):
        draw.text((22, top + i * cell + cell // 3), str(cols[i])[:14], fill=(40, 45, 55), font=f_lbl)
        draw.text((left + i * cell + 4, top - 18), str(cols[i])[:8], fill=(40, 45, 55), font=f_lbl)
        for j in range(k):
            val = float(corr_df.iloc[i, j])
            if val >= 0:
                intensity = int(255 - 180 * min(val, 1.0))
                color = (intensity, intensity, 255)
            else:
                intensity = int(255 - 180 * min(abs(val), 1.0))
                color = (255, intensity, intensity)
            x0, y0 = left + j * cell, top + i * cell
            draw.rectangle([x0, y0, x0 + cell - 2, y0 + cell - 2], fill=color, outline=(220, 225, 235))
            draw.text((x0 + 6, y0 + cell // 3), f"{val:.2f}", fill=(20, 20, 30), font=f_lbl)
    img.save(out_path, format="PNG")


def generate_charts_for_dataframe(
    df: pd.DataFrame,
    output_dir: str | Path,
    table_name: str = "main",
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Select, generate, and validate static PNG + optional interactive HTML charts."""
    cfg = settings or load_settings()
    out = ensure_dir(output_dir)
    has_mpl = importlib.util.find_spec("matplotlib") is not None
    has_plotly = importlib.util.find_spec("plotly") is not None
    renderer = "matplotlib" if has_mpl else "pillow_raster_fallback"

    if has_mpl:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

    roles = _filter_analytical_columns(df, cfg)
    measures = roles["measures"]
    dimensions = roles["dimensions"]
    time_cols = roles["time_cols"]
    max_cats = int(cfg.get("runtime", {}).get("max_categories_for_chart", 12))

    charts: list[dict[str, Any]] = []

    # 1. Numeric distribution histogram (top measure)
    if measures:
        m = measures[0]
        vals = pd.to_numeric(df[m], errors="coerce").dropna().to_numpy(dtype=float)
        if len(vals) >= 5:
            png_path = out / f"chart_{sanitize_filename(table_name)}_dist_{sanitize_filename(m)}.png"
            title = f"Distribution of {m}"
            subtitle = f"n={len(vals):,} | mean={np.mean(vals):,.2f} | median={np.median(vals):,.2f}"
            if has_mpl:
                fig, ax = plt.subplots(figsize=(8, 4.8))
                ax.hist(vals, bins=min(20, max(5, int(math.sqrt(len(vals))))), color="#10b981", edgecolor="white")
                ax.axvline(float(np.median(vals)), color="#1d4ed8", linestyle="--", label="Median")
                ax.set_title(f"{title}\n{subtitle}")
                ax.set_xlabel(m)
                ax.set_ylabel("Count")
                ax.legend()
                fig.tight_layout()
                fig.savefig(png_path, dpi=140)
                plt.close(fig)
            else:
                _pil_histogram(vals, title, subtitle, m, png_path)

            charts.append({
                "chart_id": f"dist_{m}",
                "chart_type": "histogram",
                "title": title,
                "subtitle": subtitle,
                "png_path": str(png_path),
                "renderer": renderer,
                "key_message": f"Distribution shape of {m} (median {np.median(vals):,.2f}, IQR {np.percentile(vals, 75) - np.percentile(vals, 25):,.2f}).",
                "validation_check": {"n_plotted": int(len(vals)), "mean_check": round(float(np.mean(vals)), 4), "passed": png_path.exists() and png_path.stat().st_size > 0},
            })

    # 2. Top categorical frequency bar chart (handling high cardinality via Other bucket)
    if dimensions:
        d = dimensions[0]
        vc = df[d].dropna().astype(str).value_counts()
        if len(vc) >= 2:
            if len(vc) > max_cats:
                top_vc = vc.head(max_cats - 1)
                other_sum = int(vc.iloc[max_cats - 1:].sum())
                labels = list(top_vc.index) + ["Other"]
                counts = [int(v) for v in top_vc.values] + [other_sum]
            else:
                labels = [str(k) for k in vc.index]
                counts = [int(v) for v in vc.values]

            png_path = out / f"chart_{sanitize_filename(table_name)}_cat_{sanitize_filename(d)}.png"
            title = f"Record Count by {d}"
            subtitle = f"n={int(vc.sum()):,} across {len(vc)} categories (zero-anchored axis)"
            if has_mpl:
                fig, ax = plt.subplots(figsize=(8, 4.8))
                ax.barh(labels[::-1], counts[::-1], color="#2563eb")
                ax.set_xlim(left=0)
                ax.set_title(f"{title}\n{subtitle}")
                ax.set_xlabel("Record Count")
                fig.tight_layout()
                fig.savefig(png_path, dpi=140)
                plt.close(fig)
            else:
                _pil_bar_chart(labels, [float(c) for c in counts], title, subtitle, "Record Count", png_path)

            charts.append({
                "chart_id": f"cat_{d}",
                "chart_type": "horizontal_bar",
                "title": title,
                "subtitle": subtitle,
                "png_path": str(png_path),
                "renderer": renderer,
                "key_message": f"'{labels[0]}' is the largest {d} category with {counts[0]:,} records ({100.0 * counts[0] / vc.sum():.1f}%).",
                "validation_check": {"sum_counts": int(sum(counts)), "expected_total": int(vc.sum()), "passed": int(sum(counts)) == int(vc.sum()) and png_path.exists()},
            })

    # 3. Grouped metric bar chart (top dimension vs top measure)
    if dimensions and measures:
        d, m = dimensions[0], measures[0]
        sub = df[[d, m]].dropna()
        sub[m] = pd.to_numeric(sub[m], errors="coerce")
        sub = sub.dropna()
        grp = sub.groupby(d)[m].agg(["mean", "count"]).sort_values("mean", ascending=False).head(10)
        if len(grp) >= 2:
            labels = [f"{idx} (n={int(row['count'])})" for idx, row in grp.iterrows()]
            vals = [float(row["mean"]) for _, row in grp.iterrows()]
            png_path = out / f"chart_{sanitize_filename(table_name)}_grp_{sanitize_filename(d)}_{sanitize_filename(m)}.png"
            title = f"Mean {m} by {d}"
            subtitle = f"Total n={len(sub):,} | Group sample sizes shown in labels"
            if has_mpl:
                fig, ax = plt.subplots(figsize=(8, 4.8))
                ax.barh(labels[::-1], vals[::-1], color="#4f46e5")
                if min(vals) >= 0:
                    ax.set_xlim(left=0)
                ax.set_title(f"{title}\n{subtitle}")
                ax.set_xlabel(f"Mean {m}")
                fig.tight_layout()
                fig.savefig(png_path, dpi=140)
                plt.close(fig)
            else:
                _pil_bar_chart(labels, vals, title, subtitle, f"Mean {m}", png_path)

            charts.append({
                "chart_id": f"grp_{d}_{m}",
                "chart_type": "grouped_bar",
                "title": title,
                "subtitle": subtitle,
                "png_path": str(png_path),
                "renderer": renderer,
                "key_message": f"Highest mean {m} occurs in {labels[0]} ({vals[0]:,.2f}) vs lowest {labels[-1]} ({vals[-1]:,.2f}).",
                "validation_check": {"groups_plotted": len(vals), "top_mean": round(vals[0], 4), "passed": png_path.exists() and png_path.stat().st_size > 0},
            })

    # 4. Time-series line chart
    if time_cols and measures:
        tc, m = time_cols[0], measures[0]
        tmp = df[[tc, m]].copy()
        tmp[tc] = pd.to_datetime(tmp[tc], errors="coerce", format="mixed")
        tmp[m] = pd.to_numeric(tmp[m], errors="coerce")
        tmp = tmp.dropna()
        if len(tmp) >= 4:
            tmp["__p"] = tmp[tc].dt.to_period("M").astype(str)
            if tmp["__p"].nunique() < 3:
                tmp["__p"] = tmp[tc].dt.to_period("D").astype(str)
            agg = tmp.groupby("__p")[m].sum().sort_index()
            if len(agg) >= 3:
                x_lbls = list(agg.index)
                y_vals = [float(v) for v in agg.values]
                png_path = out / f"chart_{sanitize_filename(table_name)}_ts_{sanitize_filename(m)}.png"
                title = f"{m} Trend Over Time ({tc})"
                subtitle = f"{len(x_lbls)} periods from {x_lbls[0]} to {x_lbls[-1]}"
                if has_mpl:
                    fig, ax = plt.subplots(figsize=(8.5, 4.5))
                    ax.plot(x_lbls, y_vals, marker="o", color="#2563eb", linewidth=2)
                    ax.set_title(f"{title}\n{subtitle}")
                    ax.set_ylabel(f"Total {m}")
                    plt.xticks(rotation=35, ha="right")
                    fig.tight_layout()
                    fig.savefig(png_path, dpi=140)
                    plt.close(fig)
                else:
                    _pil_line_chart(x_lbls, y_vals, title, subtitle, f"Sum {m}", png_path)

                charts.append({
                    "chart_id": f"ts_{m}",
                    "chart_type": "line_chart",
                    "title": title,
                    "subtitle": subtitle,
                    "png_path": str(png_path),
                    "renderer": renderer,
                    "key_message": f"{m} moved from {y_vals[0]:,.2f} ({x_lbls[0]}) to {y_vals[-1]:,.2f} ({x_lbls[-1]}).",
                    "validation_check": {"periods_plotted": len(x_lbls), "total_sum": round(sum(y_vals), 4), "passed": png_path.exists()},
                })

    # 5. Scatter plot & Correlation Heatmap (>= 2 measures)
    if len(measures) >= 2:
        m1, m2 = measures[0], measures[1]
        sub = df[[m1, m2]].apply(pd.to_numeric, errors="coerce").dropna()
        if len(sub) >= 10:
            r_val = float(sub[m1].corr(sub[m2]))
            png_path = out / f"chart_{sanitize_filename(table_name)}_scatter_{sanitize_filename(m1)}_{sanitize_filename(m2)}.png"
            title = f"{m1} vs {m2}"
            subtitle = f"n={len(sub):,} | Pearson r={r_val:.3f}"
            if has_mpl:
                fig, ax = plt.subplots(figsize=(7.5, 4.8))
                ax.scatter(sub[m1], sub[m2], alpha=0.65, color="#6366f1")
                ax.set_title(f"{title}\n{subtitle}")
                ax.set_xlabel(m1)
                ax.set_ylabel(m2)
                fig.tight_layout()
                fig.savefig(png_path, dpi=140)
                plt.close(fig)
            else:
                _pil_scatter_chart(sub[m1].to_numpy(), sub[m2].to_numpy(), title, subtitle, m1, m2, png_path)

            charts.append({
                "chart_id": f"scatter_{m1}_{m2}",
                "chart_type": "scatter",
                "title": title,
                "subtitle": subtitle,
                "png_path": str(png_path),
                "renderer": renderer,
                "key_message": f"Observed relationship between {m1} and {m2} (r={r_val:.3f}, n={len(sub):,}).",
                "validation_check": {"n_plotted": int(len(sub)), "pearson_r": round(r_val, 4), "passed": png_path.exists()},
            })

        corr_df = df[measures[:8]].apply(pd.to_numeric, errors="coerce").corr()
        if corr_df.shape[0] >= 2:
            png_path = out / f"chart_{sanitize_filename(table_name)}_corr_heatmap.png"
            title = "Numeric Correlation Matrix (Pearson r)"
            subtitle = f"{corr_df.shape[0]} numeric measures"
            if has_mpl:
                fig, ax = plt.subplots(figsize=(7.5, 6))
                im = ax.imshow(corr_df.values, cmap="coolwarm", vmin=-1, vmax=1)
                ax.set_xticks(range(len(corr_df.columns)))
                ax.set_yticks(range(len(corr_df.columns)))
                ax.set_xticklabels(corr_df.columns, rotation=35, ha="right")
                ax.set_yticklabels(corr_df.columns)
                fig.colorbar(im, ax=ax)
                ax.set_title(title)
                fig.tight_layout()
                fig.savefig(png_path, dpi=140)
                plt.close(fig)
            else:
                _pil_heatmap(corr_df, title, subtitle, png_path)

            charts.append({
                "chart_id": "corr_heatmap",
                "chart_type": "heatmap",
                "title": title,
                "subtitle": subtitle,
                "png_path": str(png_path),
                "renderer": renderer,
                "key_message": "Pairwise linear correlations across numeric measures.",
                "validation_check": {"matrix_dim": int(corr_df.shape[0]), "passed": png_path.exists()},
            })

    # Optional interactive Plotly HTML chart
    interactive_html = None
    if has_plotly and measures and dimensions:
        import plotly.express as px
        fig = px.box(df, x=dimensions[0], y=measures[0], title=f"{measures[0]} Distribution by {dimensions[0]} (Interactive)")
        interactive_html = str(out / f"interactive_{sanitize_filename(table_name)}.html")
        fig.write_html(interactive_html, include_plotlyjs="cdn")

    manifest = {
        "table_name": table_name,
        "renderer_used": renderer,
        "plotly_available": has_plotly,
        "interactive_chart_html": interactive_html,
        "charts_generated": len(charts),
        "all_validations_passed": all(c["validation_check"]["passed"] for c in charts) if charts else True,
        "charts": charts,
    }
    safe_json_dump(manifest, out / f"charts_manifest_{sanitize_filename(table_name)}.json")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate validated static and interactive charts (Module 9).")
    parser.add_argument("--input", required=True, help="Input dataset path.")
    parser.add_argument("--output-dir", default="./charts_out", help="Output directory.")
    args = parser.parse_args()
    ing = ingest_file(args.input)
    if ing.get("status") != "ingested" or not ing.get("tables"):
        raise RuntimeError(f"Cannot chart '{args.input}': {ing.get('error', ing.get('status'))}")
    results = {}
    for tname, df in ing["tables"].items():
        label = tname if len(ing["tables"]) > 1 else Path(args.input).stem
        results[label] = generate_charts_for_dataframe(df, args.output_dir, label)
    print(json.dumps(to_json_safe(results), indent=2))


if __name__ == "__main__":
    main()
