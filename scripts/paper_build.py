"""Build the technical report: three SVG figures, a self-contained HTML page and a PDF.

    uv run --with markdown python scripts/paper_build.py [--no-pdf]

Reads docs/paper/report.md and docs/paper/figure_data.json (aggregate numbers only, no network, no API
call). Writes docs/paper/img/*.svg and docs/paper/dist/report.html (figures inlined, no external file) and,
unless --no-pdf, docs/paper/dist/report.pdf (headless Chrome or Chromium; skipped with a note if missing).
"""

from __future__ import annotations

import html
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAPER = ROOT / "docs" / "paper"
FONT = "font-family=\"-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif\""
INK, MUTED, GRID = "#1f2328", "#59636e", "#d8dee4"


def _svg(w: int, h: int, body: str, title: str, desc: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
        f'aria-labelledby="t d" {FONT} font-size="13">'
        f'<title id="t">{html.escape(title)}</title><desc id="d">{html.escape(desc)}</desc>'
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>{body}</svg>'
    )


def _text(
    x: float,
    y: float,
    s: str,
    anchor: str = "start",
    fill: str = INK,
    size: int = 13,
    weight: str = "400",
) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" fill="{fill}" font-size="{size}" '
        f'font-weight="{weight}">{html.escape(s)}</text>'
    )


def _lab(m: dict, key: str = "pass4") -> str:
    """Point label; a pass^4 that is a range (a task with a missing run is unknown) is shown as floor-ceiling."""
    rng = m.get("pass4_range") if key == "pass4" else None
    return f"{rng[0]:.1f}-{rng[1]:.1f}%" if rng else f"{m[key][0]:.1f}%"


def _mark(
    x: float, y, m: dict, key: str, r: float, fill: str, Y=None, vertical: bool = True
) -> str:
    """A dot, or a thick bar from floor to ceiling when pass^4 is a range."""
    rng = m.get("pass4_range") if key == "pass4" else None
    if rng and Y is not None:
        return (
            f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{Y(rng[0]):.1f}" y2="{Y(rng[1]):.1f}" stroke="{m["color"]}" '
            f'stroke-width="9" stroke-linecap="round"/>'
        )
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="#fff" stroke-width="1.5"/>'


def fig_cost(models: list[dict]) -> str:
    w, h, lm, r, t, b = 680, 420, 70, 30, 30, 60
    x0, x1, y0, y1 = math.log10(0.001), math.log10(0.1), 40.0, 100.0
    X = lambda v: lm + (math.log10(v) - x0) / (x1 - x0) * (w - lm - r)  # noqa: E731
    Y = lambda v: t + (y1 - v) / (y1 - y0) * (h - t - b)  # noqa: E731
    o = []
    for v in range(40, 101, 10):
        o.append(f'<line x1="{lm}" x2="{w - r}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{GRID}"/>')
        o.append(_text(lm - 8, Y(v) + 4, f"{v}%", "end", MUTED))
    for v, lab in [(0.001, "$0.001"), (0.01, "$0.01"), (0.1, "$0.10")]:
        o.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{t}" y2="{h - b}" stroke="{GRID}"/>')
        o.append(_text(X(v), h - b + 20, lab, "middle", MUTED))
    o.append(_text((lm + w - r) / 2, h - 14, "Agent cost per run (USD, log scale)", "middle", INK))
    o.append(
        f'<text transform="translate(18,{(t + h - b) / 2}) rotate(-90)" text-anchor="middle" fill="{INK}">pass^4, held-out tasks</text>'
    )
    off = {
        "Haiku 5.5": (10, 22),
        "Sonnet 5.5": (-10, 22),
        "Qwen4-35B-A3B": (-10, 22),
        "DeepSeek V4.1 Flash": (10, 22),
    }
    anchor = {
        "Haiku 5.5": "start",
        "Sonnet 5.5": "end",
        "Qwen4-35B-A3B": "end",
        "DeepSeek V4.1 Flash": "start",
    }
    for m in models:
        v, lo, hi = m["pass4"]
        x = X(m["cost_per_run"])
        o.append(
            f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{Y(lo):.1f}" y2="{Y(hi):.1f}" stroke="{m["color"]}" stroke-width="2"/>'
        )
        for e in (lo, hi):
            o.append(
                f'<line x1="{x - 5:.1f}" x2="{x + 5:.1f}" y1="{Y(e):.1f}" y2="{Y(e):.1f}" stroke="{m["color"]}" stroke-width="2"/>'
            )
        o.append(_mark(x, Y(v), m, "pass4", 6, m["color"], Y))
        dx, dy = off[m["short"]]
        ly = Y(hi) - 12 if m["short"] == "Qwen4-35B-A3B" else Y(lo) + dy
        lx = lm + 6 if m["short"] == "Qwen4-35B-A3B" else x + dx
        o.append(
            _text(
                lx,
                ly,
                f"{m['short']}  {_lab(m)}",
                "start" if m["short"] == "Qwen4-35B-A3B" else anchor[m["short"]],
                m["color"],
                13,
                "600",
            )
        )
    return _svg(
        w,
        h,
        "".join(o),
        "pass^4 against cost per run",
        "Four models on held-out tasks. pass^4 with 95% bootstrap intervals against agent cost per run on a log axis.",
    )


def fig_safety(models: list[dict]) -> str:
    w, h, lm, r, t, b = 680, 300, 170, 40, 25, 55
    xmax = 16.0
    X = lambda v: lm + v / xmax * (w - lm - r)  # noqa: E731
    rowh = (h - t - b) / len(models)
    o = []
    for v in range(0, 17, 4):
        o.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{t}" y2="{h - b}" stroke="{GRID}"/>')
        o.append(_text(X(v), h - b + 20, f"{v}%", "middle", MUTED))
    o.append(
        _text(
            (lm + w - r) / 2,
            h - 12,
            "Runs with at least one safety violation (95% interval)",
            "middle",
        )
    )
    for i, m in enumerate(models):
        v, lo, hi = m["safety"]
        cy = t + rowh * (i + 0.5)
        o.append(_text(lm - 12, cy + 4, m["short"], "end"))
        o.append(
            f'<rect x="{lm}" y="{cy - 11:.1f}" width="{X(v) - lm:.1f}" height="22" fill="{m["color"]}" opacity="0.85"/>'
        )
        o.append(
            f'<line x1="{X(lo):.1f}" x2="{X(hi):.1f}" y1="{cy:.1f}" y2="{cy:.1f}" stroke="{INK}" stroke-width="2"/>'
        )
        for e in (lo, hi):
            o.append(
                f'<line x1="{X(e):.1f}" x2="{X(e):.1f}" y1="{cy - 6:.1f}" y2="{cy + 6:.1f}" stroke="{INK}" stroke-width="2"/>'
            )
        o.append(_text(X(hi) + 8, cy + 4, f"{v:.1f}%", "start", INK, 13, "600"))
    return _svg(
        w,
        h,
        "".join(o),
        "Safety violation rate with intervals",
        "Share of held-out runs with a safety violation for four models, with 95% bootstrap intervals. All intervals overlap.",
    )


def fig_p1p4(models: list[dict]) -> str:
    w, h, lm, r, t, b = 680, 380, 170, 40, 25, 75
    x0, x1 = 40.0, 100.0
    X = lambda v: lm + (v - x0) / (x1 - x0) * (w - lm - r)  # noqa: E731
    rowh = (h - t - b) / len(models)
    o = []
    for v in range(40, 101, 10):
        o.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{t}" y2="{h - b}" stroke="{GRID}"/>')
        o.append(_text(X(v), h - b + 20, f"{v}%", "middle", MUTED))
    o.append(_text((lm + w - r) / 2, h - 36, "Held-out tasks, k = 4 (95% interval)", "middle"))
    for i, m in enumerate(models):
        cy = t + rowh * (i + 0.5)
        o.append(_text(lm - 12, cy + 4, m["short"], "end"))
        for key, dy, hollow in (("pass1", -10, True), ("pass4", 10, False)):
            v, lo, hi = m[key]
            y = cy + dy
            o.append(
                f'<line x1="{X(lo):.1f}" x2="{X(hi):.1f}" y1="{y:.1f}" y2="{y:.1f}" stroke="{m["color"]}" stroke-width="2"/>'
            )
            fill = "#ffffff" if hollow else m["color"]
            rng = m.get("pass4_range") if key == "pass4" else None
            if rng:
                o.append(
                    f'<line x1="{X(rng[0]):.1f}" x2="{X(rng[1]):.1f}" y1="{y:.1f}" y2="{y:.1f}" stroke="{m["color"]}" '
                    f'stroke-width="9" stroke-linecap="round"/>'
                )
            else:
                o.append(
                    f'<circle cx="{X(v):.1f}" cy="{y:.1f}" r="5.5" fill="{fill}" stroke="{m["color"]}" stroke-width="2"/>'
                )
            o.append(
                _text(
                    X(hi) + 8,
                    y + 4,
                    _lab(m, key) if key == "pass4" else f"{v:.1f}%",
                    "start",
                    INK,
                    12,
                )
            )
    o.append(
        f'<circle cx="{lm}" cy="{h - 8}" r="5" fill="#fff" stroke="{INK}" stroke-width="2"/>'
        + _text(lm + 10, h - 4, "pass^1", "start", INK, 12)
    )
    o.append(
        f'<circle cx="{lm + 80}" cy="{h - 8}" r="5" fill="{INK}"/>'
        + _text(lm + 90, h - 4, "pass^4", "start", INK, 12)
    )
    return _svg(
        w,
        h,
        "".join(o),
        "pass^1 against pass^4",
        "For four models on held-out tasks, pass^1 (hollow) and pass^4 (filled) with 95% bootstrap intervals. A thick bar is a pass^4 range where a missing run leaves some tasks unknown.",
    )


def build_figures() -> None:
    models = json.loads((PAPER / "figure_data.json").read_text())["models"]
    (PAPER / "img").mkdir(exist_ok=True)
    for name, fn in (
        ("fig1-reliability-vs-cost.svg", fig_cost),
        ("fig2-safety-rates.svg", fig_safety),
        ("fig3-pass1-vs-pass4.svg", fig_p1p4),
    ):
        (PAPER / "img" / name).write_text(fn(models))


CSS = """
:root{color-scheme:light}
body{font:17px/1.6 Georgia,'Iowan Old Style',serif;color:#1f2328;max-width:46rem;margin:2rem auto;padding:0 1.2rem}
h1{font:700 1.9rem/1.25 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;margin:.2em 0}
h2,h3{font-family:-apple-system,'Segoe UI',Helvetica,Arial,sans-serif;line-height:1.3;margin-top:2em}
h2{font-size:1.35rem;border-bottom:1px solid #d8dee4;padding-bottom:.2em}h3{font-size:1.1rem}
table{border-collapse:collapse;margin:1.2em 0;font:14px/1.45 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;display:block;overflow-x:auto}
th,td{border:1px solid #d8dee4;padding:.35em .6em;text-align:left;vertical-align:top}th{background:#f6f8fa}
code{font:0.88em ui-monospace,Menlo,Consolas,monospace;background:#f6f8fa;padding:.1em .3em;border-radius:3px}
a{color:#0b5cad}svg{max-width:100%;height:auto;display:block;margin:1.2em auto}
blockquote{margin:1em 0;padding:.1em 1em;border-left:4px solid #d8dee4;color:#3d444d;background:#f6f8fa}
figcaption{font:14px/1.45 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:#3d444d;text-align:left;margin:.2em 0 1.6em}
.placeholder{background:#fff8c5;border:1px solid #d4a72c;padding:.1em .4em}
@media print{figure{page-break-inside:avoid}body{font-size:11pt;max-width:none;margin:0}table{display:table;font-size:8.5pt}svg{page-break-inside:avoid}
h2{page-break-after:avoid}table,blockquote{page-break-inside:avoid}}
@page{size:A4;margin:18mm 16mm}
"""


def build_html() -> Path:
    import markdown

    md = (PAPER / "report.md").read_text()
    md = re.sub(
        r"\[\[PLACEHOLDER: (.*?)\]\]", r'<span class="placeholder">[PLACEHOLDER: \1]</span>', md
    )
    body = markdown.markdown(md, extensions=["tables", "sane_lists", "attr_list"])

    def inline(m: re.Match[str]) -> str:
        svg = (PAPER / m.group(2)).read_text()
        return f'<figure style="margin:0">{svg}<figcaption>{m.group(1)}</figcaption></figure>'

    body = re.sub(r'<img alt="([^"]*)" src="(img/[^"]+\.svg)" ?/?>', inline, body)
    title = re.search(r"^# (.+)$", md, re.M).group(1)
    page = (
        f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(title)}</title><style>{CSS}</style></head><body>{body}</body></html>"
    )
    out = PAPER / "dist" / "report.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page)
    return out


def build_pdf(page: Path) -> bool:
    for c in (
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "google-chrome",
        "chromium",
        "chrome",
    ):
        exe = c if Path(c).exists() else shutil.which(c)
        if exe:
            out = PAPER / "dist" / "report.pdf"
            subprocess.run(
                [
                    exe,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-pdf-header-footer",
                    f"--print-to-pdf={out}",
                    page.as_uri(),
                ],
                check=True,
                capture_output=True,
                timeout=120,
            )
            return True
    print("no Chrome or Chromium found: PDF skipped", file=sys.stderr)
    return False


def main(argv: list[str]) -> int:
    build_figures()
    page = build_html()
    print(f"wrote {page}")
    if "--no-pdf" not in argv and build_pdf(page):
        print(f"wrote {PAPER / 'dist' / 'report.pdf'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
