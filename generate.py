#!/usr/bin/env python3
"""Generate animated contribution-squares SVG cards for a GitHub profile README.

Reads stats.json, writes dark cards to assets/ and light cards to assets/light/.
Every card is a self-contained SVG with CSS animations (GitHub renders these
inside <img> tags): squares build themselves, hold, clear, and rebuild in a loop.

Usage:
    python3 generate.py            # build from stats.json
    python3 generate.py --fetch    # refresh stats.json from the GitHub API first
                                   # (GITHUB_TOKEN env var optional)
Requires: Pillow (pip install pillow) for the photo grid.
"""

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
W = 900          # canvas width for every card
PAD = 28         # side padding

THEMES = {
    "dark": {
        "bg": "#0d1117", "panel": "#161b22", "border": "#30363d",
        "text": "#e6edf3", "muted": "#7d8590", "accent": "#a371f7",
        "greens": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
    },
    "light": {
        "bg": "#ffffff", "panel": "#f6f8fa", "border": "#d0d7de",
        "text": "#1f2328", "muted": "#59636e", "accent": "#8250df",
        "greens": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
    },
}

MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"

# 5x7 pixel font (only the glyphs we need, plus the rest of A-Z for reuse)
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["###..", "#..#.", "#...#", "#...#", "#...#", "#..#.", "###.."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "##..#", "#.#.#", "#..##", "#..##", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    " ": ["....."] * 7,
}

LANG_COLORS = {
    "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "HTML": "#e34c26",
    "CSS": "#663399", "PHP": "#4F5D95", "Python": "#3572A5",
}


def css(theme, duration, extra=""):
    """Shared keyframes. Phase offsets come from per-element animation-delay,
    which CSS preserves across iterations, so staggered loops stay in sync."""
    t = THEMES[theme]
    return f"""<style>
text{{font-family:{MONO};fill:{t['text']}}}
.sans{{font-family:{SANS}}}
.muted{{fill:{t['muted']}}} .accent{{fill:{t['accent']}}}
.pop,.fadeup,.drop,.flip,.ns,.sq{{animation-duration:{duration}s;animation-timing-function:ease-in-out;animation-iteration-count:infinite;animation-fill-mode:backwards;transform-box:fill-box;transform-origin:center}}
.pop{{animation-name:pop}} .fadeup{{animation-name:fadeup}}
.drop{{animation-name:drop}} .flip{{animation-name:flip}}
.ns{{animation-name:lightup}} .sq{{animation-name:pop}}
@keyframes pop{{0%{{opacity:0;transform:scale(.15)}}6%{{opacity:1;transform:scale(1.18)}}9%{{opacity:1;transform:scale(1)}}88%{{opacity:1;transform:scale(1)}}96%,100%{{opacity:0;transform:scale(.15)}}}}
@keyframes fadeup{{0%{{opacity:0;transform:translateY(12px)}}7%{{opacity:1;transform:translateY(0)}}88%{{opacity:1;transform:translateY(0)}}96%,100%{{opacity:0;transform:translateY(12px)}}}}
@keyframes drop{{0%{{opacity:0;transform:translateY(-52px)}}7%{{opacity:1;transform:translateY(0)}}88%{{opacity:1;transform:translateY(0)}}96%,100%{{opacity:0;transform:translateY(-52px)}}}}
@keyframes flip{{0%{{opacity:0;transform:scaleY(.08)}}7%{{opacity:1;transform:scaleY(1)}}88%{{opacity:1;transform:scaleY(1)}}96%,100%{{opacity:0;transform:scaleY(.08)}}}}
@keyframes lightup{{0%{{fill:{t['greens'][0]};opacity:.4}}8%{{fill:var(--c);opacity:1}}88%{{fill:var(--c);opacity:1}}96%,100%{{fill:{t['greens'][0]};opacity:.4}}}}
{extra}
</style>"""


def svg(theme, height, duration, body, extra_css=""):
    t = THEMES[theme]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" '
        f'viewBox="0 0 {W} {height}" role="img">\n'
        + css(theme, duration, extra_css)
        + f'\n<rect x="1" y="1" width="{W-2}" height="{height-2}" rx="16" '
          f'fill="{t["bg"]}" stroke="{t["border"]}"/>\n'
        + body + "\n</svg>\n"
    )


def title(theme, text, delay=0.1):
    """Section title with a 3-square motif."""
    t = THEMES[theme]
    sq = "".join(
        f'<rect class="pop" x="{PAD + i*17}" y="30" width="13" height="13" rx="3" '
        f'fill="{t["greens"][2+i]}" style="animation-delay:{delay + i*0.12:.2f}s"/>'
        for i in range(3))
    return (sq + f'<text class="sans fadeup" x="{PAD+58}" y="44" font-size="21" '
            f'font-weight="700" style="animation-delay:{delay:.2f}s">{escape(text)}</text>')


def photo_levels(path, n=40):
    """Photo -> n x n grid of brightness levels 0..4 (bright face = high level)."""
    from PIL import Image, ImageOps
    im = Image.open(path).convert("RGB")
    w, h = im.size
    side = min(w, h)
    im = im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
    im = im.resize((n, n), Image.LANCZOS).convert("L")
    im = ImageOps.autocontrast(im, cutoff=2)
    px = list(im.getdata())
    levels = []
    for v in px:  # gamma lift so mid-tones separate into distinct greens
        g = (v / 255.0) ** 0.82
        levels.append(min(4, int(g * 5)))
    return [levels[r * n:(r + 1) * n] for r in range(n)]


def header(theme, s, levels):
    t = THEMES[theme]
    parts = []
    # photo frame + 40x40 square grid
    parts.append(f'<rect x="20" y="24" width="296" height="296" rx="12" '
                 f'fill="{t["panel"]}" stroke="{t["border"]}"/>')
    rects = []
    for r in range(40):
        for c in range(40):
            lvl = levels[r][c]
            delay = (r + c) * 0.011
            rects.append(
                f'<rect class="sq" x="{28 + c*7}" y="{32 + r*7}" '
                f'fill="{t["greens"][lvl]}" style="animation-delay:{delay:.2f}s"/>')
    parts.append("".join(rects))
    # name in squares, letters light up in sequence
    pitch, sq = 9.5, 8
    x0, y = 348, 36
    letter_i = 0
    for line in s["name_lines"]:
        x = x0
        for ch in line:
            glyph = FONT[ch]
            for r in range(7):
                for c in range(5):
                    if glyph[r][c] == "#":
                        shade = t["greens"][2 + (letter_i * 7 + r * 3 + c) % 3]
                        delay = 0.7 + letter_i * 0.2 + (r + c) * 0.015
                        parts.append(
                            f'<rect class="ns" x="{x + c*pitch:.1f}" y="{y + r*pitch:.1f}" '
                            f'width="{sq}" height="{sq}" rx="1.6" fill="{shade}" '
                            f'style="--c:{shade};animation-delay:{delay:.2f}s"/>')
            x += 7 * pitch
            letter_i += 1
        y += 7 * pitch + 16
    # subtitle with accent squares
    for i in range(3):
        parts.append(f'<rect class="pop" x="{x0 + i*17}" y="284" width="13" height="13" '
                     f'rx="3" fill="{t["accent"]}" opacity="{1 - i*0.3:.1f}" '
                     f'style="animation-delay:{3.1 + i*0.12:.2f}s"/>')
    parts.append(f'<text class="sans fadeup" x="{x0+58}" y="297" font-size="19" '
                 f'font-weight="700" style="animation-delay:3.2s">{escape(s["subtitle"])}</text>')
    parts.append(f'<text class="fadeup muted" x="{x0+58}" y="324" font-size="16" '
                 f'style="animation-delay:3.45s">{escape(s["subtitle2"])}</text>')
    extra = ".sq{width:5.8px;height:5.8px;rx:1.2px}"
    return svg(theme, 344, 16, "\n".join(parts), extra)


def about(theme, s):
    t = THEMES[theme]
    parts = []
    for i, col in enumerate(["#f85149", "#d29922", "#3fb950"]):
        parts.append(f'<circle cx="{40 + i*24}" cy="34" r="6.5" fill="{col}"/>')
    parts.append(f'<text class="muted fadeup" x="122" y="40" font-size="15" '
                 f'style="animation-delay:.1s">$ git log --oneline --graph</text>')
    parts.append(f'<line x1="{PAD}" y1="56" x2="{W-PAD}" y2="56" stroke="{t["border"]}"/>')
    y0, step = 98, 43
    y_last = y0 + step * (len(s["about"]) - 1)
    length = y_last - y0 + 14
    parts.append(
        f'<line class="branch" x1="64" y1="{y0-14}" x2="64" y2="{y_last+8}" '
        f'stroke="{t["greens"][3]}" stroke-width="3" stroke-linecap="round" '
        f'stroke-dasharray="{length}" stroke-dashoffset="0"/>')
    for i, (hsh, msg) in enumerate(s["about"]):
        y = y0 + i * step
        d = 0.5 + i * 0.45
        parts.append(f'<circle class="pop" cx="64" cy="{y-5}" r="7" '
                     f'fill="{t["greens"][4]}" stroke="{t["bg"]}" stroke-width="3" '
                     f'style="animation-delay:{d:.2f}s"/>')
        tag = ' <tspan class="accent">(HEAD -&gt; main)</tspan>' if i == 0 else ""
        parts.append(
            f'<text class="fadeup" x="92" y="{y}" font-size="16" '
            f'style="animation-delay:{d+0.1:.2f}s">'
            f'<tspan class="accent">{hsh}</tspan>  {escape(msg)}{tag}</text>')
    extra = (f".branch{{animation:draw 13s ease-in-out infinite;animation-fill-mode:backwards}}"
             f"@keyframes draw{{0%{{stroke-dashoffset:{length}}}14%{{stroke-dashoffset:0}}"
             f"88%{{stroke-dashoffset:0}}96%,100%{{stroke-dashoffset:{length}}}}}")
    return svg(theme, y_last + 42, 13, "\n".join(parts), extra)


def stack(theme, s):
    t = THEMES[theme]
    parts = [title(theme, "Web development")]
    cols, cw, ch, gap = 4, 200.5, 76, 14
    for i, (name, sub, color) in enumerate(s["stack"]):
        x = PAD + (i % cols) * (cw + gap)
        y = 64 + (i // cols) * (ch + gap)
        d = 0.3 + i * 0.09
        inner = [f'<rect width="{cw}" height="{ch}" rx="12" fill="{t["panel"]}" '
                 f'stroke="{t["border"]}"/>']
        for r in range(3):  # 3x3 brand squares, varying opacity
            for c in range(3):
                op = 0.35 + 0.65 * ((r * 3 + c + i) % 4) / 3
                inner.append(f'<rect x="{16 + c*11}" y="{22 + r*11}" width="8.5" '
                             f'height="8.5" rx="2" fill="{color}" opacity="{op:.2f}"/>')
        inner.append(f'<text class="sans" x="58" y="36" font-size="17" '
                     f'font-weight="700">{escape(name)}</text>')
        inner.append(f'<text class="sans muted" x="58" y="57" font-size="12.5">'
                     f'{escape(sub)}</text>')
        parts.append(f'<g class="flip" transform="translate({x:.0f},{y})" '
                     f'style="animation-delay:{d:.2f}s">' + "".join(inner) + "</g>")
    return svg(theme, 64 + 4 * ch + 3 * gap + 26, 13, "\n".join(parts))


def stats_card(theme, s):
    t = THEMES[theme]
    parts = [title(theme, "By the numbers")]
    data = [(str(s["repos_total"]), "Repositories", 10),
            (str(s["websites_shipped"]), "Websites shipped", 12),
            (str(s["years_building"]), "Years building", 4),
            (str(s["public_repos"]), "Public repos", 7)]
    base, pitch, bh, bw = 262, 16, 12.5, 64
    parts.append(f'<line x1="{PAD}" y1="{base+8}" x2="{W-PAD}" y2="{base+8}" '
                 f'stroke="{t["border"]}" stroke-width="2"/>')
    for i, (num, label, blocks) in enumerate(data):
        cx = 140 + i * 207
        for b in range(blocks):  # b=0 is the bottom block, drops first
            frac = b / max(1, blocks - 1)
            lvl = 1 + round(frac * 3)
            color = t["accent"] if (i == 1 and b == blocks - 1) else t["greens"][lvl]
            y = base - (b + 1) * pitch + (pitch - bh)
            d = 0.3 + i * 0.18 + b * 0.08
            parts.append(f'<rect class="drop" x="{cx - bw//2}" y="{y:.0f}" width="{bw}" '
                         f'height="{bh}" rx="3.5" fill="{color}" '
                         f'style="animation-delay:{d:.2f}s"/>')
        top = base - blocks * pitch
        d = 0.3 + i * 0.18 + blocks * 0.08
        parts.append(f'<text class="sans fadeup" x="{cx}" y="{top - 12}" font-size="31" '
                     f'font-weight="800" text-anchor="middle" '
                     f'style="animation-delay:{d:.2f}s">{escape(num)}</text>')
        parts.append(f'<text class="fadeup muted" x="{cx}" y="{base + 34}" font-size="15" '
                     f'text-anchor="middle" style="animation-delay:{d+0.15:.2f}s">'
                     f'{escape(label)}</text>')
    return svg(theme, 320, 13, "\n".join(parts))


def languages(theme, s):
    t = THEMES[theme]
    parts = [title(theme, "Top languages — every square is 1%")]
    langs = sorted(s["languages"].items(), key=lambda kv: -kv[1])
    total = sum(v for _, v in langs) or 1
    counts = [(name, round(v * 100 / total)) for name, v in langs]
    counts[0] = (counts[0][0], counts[0][1] + (100 - sum(c for _, c in counts)))
    cells = []
    for name, n in counts:
        cells += [LANG_COLORS.get(name, t["greens"][3])] * n
    cells = (cells + [t["greens"][0]] * 100)[:100]
    for i, color in enumerate(cells):
        x = 40 + (i % 10) * 25
        y = 66 + (i // 10) * 25
        parts.append(f'<rect class="pop" x="{x}" y="{y}" width="21" height="21" rx="4.5" '
                     f'fill="{color}" style="animation-delay:{0.3 + i*0.018:.2f}s"/>')
    for i, (name, n) in enumerate(counts):
        y = 96 + i * 46
        d = 0.6 + i * 0.25
        color = LANG_COLORS.get(name, t["greens"][3])
        parts.append(f'<g class="fadeup" style="animation-delay:{d:.2f}s">'
                     f'<rect x="340" y="{y-15}" width="16" height="16" rx="4" fill="{color}"/>'
                     f'<text class="sans" x="368" y="{y}" font-size="17" '
                     f'font-weight="600">{escape(name)}</text>'
                     f'<text class="muted" x="852" y="{y}" font-size="16" '
                     f'text-anchor="end">{n}%</text>'
                     f'<rect x="340" y="{y+10}" width="512" height="6" rx="3" '
                     f'fill="{t["greens"][0]}"/>'
                     f'<rect x="340" y="{y+10}" width="{512*n/100:.0f}" height="6" rx="3" '
                     f'fill="{color}"/></g>')
    return svg(theme, 330, 13, "\n".join(parts))


def projects(theme, s):
    t = THEMES[theme]
    parts = [title(theme, "Featured projects")]
    cw, ch, gap = 414, 112, 16
    for i, (name, desc, lang) in enumerate(s["projects"]):
        x = PAD + (i % 2) * (cw + gap)
        y = 64 + (i // 2) * (ch + gap)
        d = 0.3 + i * 0.22
        words, lines, cur = desc.split(), [], ""
        for wd in words:
            if len(cur) + len(wd) + 1 > 52:
                lines.append(cur); cur = wd
            else:
                cur = f"{cur} {wd}".strip()
        lines.append(cur)
        inner = [f'<rect width="{cw}" height="{ch}" rx="12" fill="{t["panel"]}" '
                 f'stroke="{t["border"]}"/>']
        for r in range(2):
            for c in range(2):
                inner.append(f'<rect x="{18 + c*13}" y="{18 + r*13}" width="10" height="10" '
                             f'rx="2.5" fill="{t["greens"][2 + (r + c) % 3]}"/>')
        inner.append(f'<text x="56" y="38" font-size="17.5" font-weight="700" '
                     f'class="accent">{escape(name)}</text>')
        for j, ln in enumerate(lines[:2]):
            inner.append(f'<text class="sans muted" x="18" y="{66 + j*21}" '
                         f'font-size="14.5">{escape(ln)}</text>')
        inner.append(f'<circle cx="25" cy="{ch-16}" r="6" '
                     f'fill="{LANG_COLORS.get(lang, t["greens"][3])}"/>'
                     f'<text class="sans muted" x="38" y="{ch-11}" font-size="13">'
                     f'{escape(lang)}</text>'
                     f'<text class="muted" x="{cw-18}" y="{ch-11}" font-size="12" '
                     f'text-anchor="end">github.com/{s["username"]}</text>')
        parts.append(f'<g class="fadeup" transform="translate({x},{y})" '
                     f'style="animation-delay:{d:.2f}s">' + "".join(inner) + "</g>")
    return svg(theme, 64 + 2 * ch + gap + 26, 13, "\n".join(parts))


def links(theme, s):
    t = THEMES[theme]
    parts = [title(theme, "Find me")]
    cw, ch, gap = 414, 64, 16
    for i, (label, value, url) in enumerate(s["links"]):
        x = PAD + (i % 2) * (cw + gap)
        y = 64 + (i // 2) * (ch + gap)
        d = 0.3 + i * 0.18
        inner = [f'<rect width="{cw}" height="{ch}" rx="12" fill="{t["panel"]}" '
                 f'stroke="{t["border"]}"/>']
        for c in range(3):
            inner.append(f'<rect x="{18 + c*15}" y="25" width="11" height="11" rx="2.5" '
                         f'fill="{t["greens"][2+c]}"/>')
        inner.append(f'<text class="sans" x="76" y="30" font-size="16.5" '
                     f'font-weight="700">{escape(label)}</text>')
        inner.append(f'<text class="muted" x="76" y="50" font-size="13.5">'
                     f'{escape(value)}</text>')
        parts.append(f'<a href="{escape(url)}"><g class="flip" '
                     f'transform="translate({x},{y})" style="animation-delay:{d:.2f}s">'
                     + "".join(inner) + "</g></a>")
    return svg(theme, 64 + 2 * ch + gap + 26, 13, "\n".join(parts))


def footer(theme, s):
    t = THEMES[theme]
    parts = [f'<text class="fadeup" x="40" y="58" font-size="17" '
             f'style="animation-delay:.1s">$ git push origin main</text>',
             f'<rect class="cursor" x="272" y="42" width="10" height="19" '
             f'fill="{t["greens"][4]}"/>']
    n = 44
    for i in range(n):
        lvl = 1 + round(i / (n - 1) * 3)
        color = t["accent"] if i == n - 1 else t["greens"][lvl]
        parts.append(f'<rect class="pop" x="{40 + i*18.2:.0f}" y="82" width="14" '
                     f'height="14" rx="3" fill="{color}" '
                     f'style="animation-delay:{0.8 + i*0.05:.2f}s"/>')
    parts.append(f'<text class="fadeup" x="40" y="138" font-size="16" '
                 f'fill="{t["greens"][4] if theme == "dark" else t["greens"][3]}" '
                 f'style="animation-delay:3.2s">Everything up-to-date</text>')
    extra = (".cursor{animation:blink 1.1s steps(1) infinite}"
             "@keyframes blink{0%,55%{opacity:1}56%,100%{opacity:0}}")
    return svg(theme, 164, 12, "\n".join(parts), extra)


def experience(theme, s):
    t = THEMES[theme]
    parts = [title(theme, "Experience")]
    y0, step = 96, 44
    for i, (label, detail) in enumerate(s["experience"]):
        y = y0 + i * step
        d = 0.3 + i * 0.22
        for c in range(2):
            parts.append(f'<rect class="pop" x="{PAD + c*15}" y="{y-13}" width="11" '
                         f'height="11" rx="2.5" fill="{t["greens"][3+c]}" '
                         f'style="animation-delay:{d + c*0.08:.2f}s"/>')
        parts.append(f'<text class="sans fadeup" x="72" y="{y}" font-size="16" '
                     f'font-weight="700" style="animation-delay:{d:.2f}s">'
                     f'{escape(label)}</text>')
        parts.append(f'<text class="sans fadeup muted" x="256" y="{y}" font-size="15.5" '
                     f'style="animation-delay:{d+0.12:.2f}s">{escape(detail)}</text>')
        if i < len(s["experience"]) - 1:
            parts.append(f'<line x1="{PAD}" y1="{y+16}" x2="{W-PAD}" y2="{y+16}" '
                         f'stroke="{t["border"]}" opacity="0.55"/>')
    return svg(theme, y0 + len(s["experience"]) * step + 8, 13, "\n".join(parts))


def skills(theme, s):
    t = THEMES[theme]
    parts = [title(theme, "Skills")]
    cw, ch, gap = 200.5, 56, 12
    y = 66
    idx = 0
    for cat, color, items in s["skills"]:
        parts.append(f'<text class="sans fadeup" x="{PAD}" y="{y+16}" font-size="15" '
                     f'font-weight="700" fill="{color}" '
                     f'style="animation-delay:{0.25 + idx*0.05:.2f}s">'
                     f'{escape(cat.upper())}</text>')
        y += 28
        for i, name in enumerate(items):
            x = PAD + (i % 4) * (cw + gap)
            by = y + (i // 4) * (ch + gap)
            d = 0.35 + idx * 0.07
            idx += 1
            inner = [f'<rect width="{cw}" height="{ch}" rx="11" fill="{t["panel"]}" '
                     f'stroke="{t["border"]}"/>']
            for c in range(3):
                inner.append(f'<rect x="{14 + c*13}" y="12" width="9.5" height="9.5" '
                             f'rx="2.2" fill="{color}" opacity="{1 - c*0.28:.2f}"/>')
            inner.append(f'<text class="sans" x="14" y="44" font-size="14.5" '
                         f'font-weight="600">{escape(name)}</text>')
            parts.append(f'<g class="flip" transform="translate({x:.0f},{by})" '
                         f'style="animation-delay:{d:.2f}s">' + "".join(inner) + "</g>")
        y += ((len(items) + 3) // 4) * (ch + gap) + 14
    return svg(theme, y + 6, 14, "\n".join(parts))


def seeded_contributions():
    """Deterministic plausible year pattern with one clear streak run.
    Replaced by real GraphQL data on --fetch when a token is available."""
    import random
    rng = random.Random(20261216)
    levels = []
    for week in range(52):
        activity = 0.34 + 0.4 * (week / 51)  # busier toward recent weeks
        for day in range(7):
            p = activity * (0.45 if day in (0, 6) else 1.0)
            if rng.random() < p:
                levels.append(rng.choices([1, 2, 3, 4], weights=[4, 3, 2, 1])[0])
            else:
                levels.append(0)
    streak_start, streak_len = 38 * 7 + 1, 24
    for i in range(streak_start, streak_start + streak_len):
        levels[i] = max(levels[i], rng.choices([2, 3, 4], weights=[2, 3, 2])[0])
    return {"levels": levels, "streak_start": streak_start, "streak_len": streak_len}


def streak(theme, s):
    t = THEMES[theme]
    data = s.get("contributions") or seeded_contributions()
    levels = (data["levels"] + [0] * 364)[:364]
    start, length = data["streak_start"], data["streak_len"]
    parts = [title(theme, "Contribution streak")]
    pitch, sq, x0, y0 = 15.4, 12.4, 50, 74
    for i, lvl in enumerate(levels):
        col, row = divmod(i, 7)
        x, y = x0 + col * pitch, y0 + row * pitch
        if start <= i < start + length:  # streak lights up day by day, in accent
            d = 1.1 + (i - start) * 0.09
            parts.append(f'<rect class="ns" x="{x:.0f}" y="{y:.0f}" width="{sq}" '
                         f'height="{sq}" rx="3" fill="{t["accent"]}" '
                         f'style="--c:{t["accent"]};animation-delay:{d:.2f}s"/>')
        else:
            d = 0.25 + col * 0.02 + row * 0.012
            parts.append(f'<rect class="pop" x="{x:.0f}" y="{y:.0f}" width="{sq}" '
                         f'height="{sq}" rx="3" fill="{t["greens"][lvl]}" '
                         f'style="animation-delay:{d:.2f}s"/>')
    ly = y0 + 7 * pitch + 26
    parts.append(f'<text class="fadeup muted" x="{x0}" y="{ly:.0f}" font-size="13.5" '
                 f'style="animation-delay:1s">Less</text>')
    for i in range(5):
        parts.append(f'<rect class="pop" x="{x0 + 44 + i*17}" y="{ly-12:.0f}" width="12.4" '
                     f'height="12.4" rx="3" fill="{t["greens"][i]}" '
                     f'style="animation-delay:{1.05 + i*0.08:.2f}s"/>')
    parts.append(f'<text class="fadeup muted" x="{x0 + 44 + 5*17 + 6}" y="{ly:.0f}" '
                 f'font-size="13.5" style="animation-delay:1.4s">More</text>')
    parts.append(f'<text class="fadeup" x="{W-PAD}" y="{ly:.0f}" font-size="14.5" '
                 f'text-anchor="end" style="animation-delay:3.4s">'
                 f'<tspan class="accent" font-weight="700">{length}-day streak</tspan>'
                 f'<tspan class="muted"> lighting up</tspan></text>')
    return svg(theme, int(ly + 30), 14, "\n".join(parts))



def api(path):
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={"Accept": "application/vnd.github+json",
                 "User-Agent": "profile-readme-generator"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_stats(s):
    """Refresh repo counts + language mix from the GitHub API. Keeps the old
    values for anything that fails, so a rate limit never breaks the build."""
    user = s["username"]
    try:
        s["public_repos"] = api(f"/users/{user}")["public_repos"]
    except Exception as e:
        print(f"warn: user fetch failed ({e}); keeping public_repos", file=sys.stderr)
    repos = []
    try:
        if os.environ.get("GITHUB_TOKEN"):
            repos = api("/user/repos?affiliation=owner&per_page=100")
            s["repos_total"] = len(repos)
        else:
            repos = api(f"/users/{user}/repos?per_page=100")
    except Exception as e:
        print(f"warn: repos fetch failed ({e}); keeping counts", file=sys.stderr)
    totals = {}
    for repo in repos[:40]:
        if repo.get("fork"):
            continue
        try:
            for lang, nbytes in api(f"/repos/{repo['full_name']}/languages").items():
                totals[lang] = totals.get(lang, 0) + nbytes
        except Exception:
            continue
    if totals:
        grand = sum(totals.values())
        top = sorted(totals.items(), key=lambda kv: -kv[1])[:5]
        s["languages"] = {k: max(1, round(v * 100 / grand)) for k, v in top}
    # Real contribution calendar needs GraphQL + token (available in Actions).
    if os.environ.get("GITHUB_TOKEN"):
        try:
            q = {"query": "query($login:String!){user(login:$login){"
                          "contributionsCollection{contributionCalendar{weeks{"
                          "contributionDays{contributionCount weekday}}}}}}",
                 "variables": {"login": user}}
            req = urllib.request.Request(
                "https://api.github.com/graphql",
                data=json.dumps(q).encode(),
                headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                         "Content-Type": "application/json",
                         "User-Agent": "profile-readme-generator"})
            with urllib.request.urlopen(req, timeout=30) as r:
                weeks = (json.load(r)["data"]["user"]["contributionsCollection"]
                         ["contributionCalendar"]["weeks"])
            days = [d for w in weeks for d in w["contributionDays"]]
            levels = [0 if d["contributionCount"] == 0 else
                      1 if d["contributionCount"] <= 2 else
                      2 if d["contributionCount"] <= 5 else
                      3 if d["contributionCount"] <= 9 else 4 for d in days]
            best = cur = start = best_start = 0
            for i, lv in enumerate(levels):
                cur = cur + 1 if lv > 0 else 0
                if cur > best:
                    best, best_start = cur, i - cur + 1
            s["contributions"] = {"levels": levels[-364:],
                                  "streak_start": max(0, best_start - (len(levels) - 364)),
                                  "streak_len": best}
        except Exception as e:
            print(f"warn: contributions fetch failed ({e}); keeping pattern",
                  file=sys.stderr)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true",
                    help="refresh stats.json from the GitHub API before building")
    args = ap.parse_args()

    stats_path = ROOT / "stats.json"
    s = json.loads(stats_path.read_text())
    if args.fetch:
        s = fetch_stats(s)
        stats_path.write_text(json.dumps(s, indent=2) + "\n")

    photo = (ROOT / s["photo"]).resolve()
    if not photo.exists() and (ROOT / "photo.b64").exists():
        import base64 as _b64
        photo.write_bytes(_b64.b64decode((ROOT / "photo.b64").read_text()))
    levels = photo_levels(photo)

    cards = {
        "header": lambda th: header(th, s, levels),
        "about": lambda th: about(th, s),
        "stack": lambda th: stack(th, s),
        "stats": lambda th: stats_card(th, s),
        "languages": lambda th: languages(th, s),
        "projects": lambda th: projects(th, s),
        "experience": lambda th: experience(th, s),
        "skills": lambda th: skills(th, s),
        "streak": lambda th: streak(th, s),
        "links": lambda th: links(th, s),
        "footer": lambda th: footer(th, s),
    }
    for theme, outdir in [("dark", ROOT / "assets"), ("light", ROOT / "assets" / "light")]:
        outdir.mkdir(parents=True, exist_ok=True)
        for name, build in cards.items():
            path = outdir / f"{name}.svg"
            path.write_text(build(theme))
            print(f"{path.relative_to(ROOT)}  {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
