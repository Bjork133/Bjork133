#!/usr/bin/env python3
"""Render the GitHub profile cards in the palette and type of bjork133.github.io.

Reads profile.json (copy, sections, repos), .profile/data.json (stats the
Expressive Profile action refreshes) and the repo list from the GitHub API,
then writes assets/*.svg and README.md. Standard library only.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
TOOLS = ROOT / "tools"

BG = "#0d1013"
PANEL = "#13171b"
LINE = "#252b31"
AMBER = "#e3a548"
AMBER_DIM = "#8a5a1e"
TEXT = "#dad6cb"
MUTED = "#8a9096"
DIM = "#2f3841"

MONO = 0.6  # JetBrains Mono advance width in em
FAMILY = "JBM, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
RAMP = " .:-=+*#%@"


def b64(name: str) -> str:
    return base64.b64encode((TOOLS / "fonts" / name).read_bytes()).decode()


def esc(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def tw(s: str, size: float) -> float:
    return len(s) * size * MONO


def clip(s: str, size: float, width: float) -> str:
    if tw(s, size) <= width:
        return s
    keep = max(1, int(width / (size * MONO)) - 1)
    return s[:keep].rstrip() + "…"


def style(cyrillic: bool = True) -> str:
    lat = b64("mono-latin.woff2")
    faces = (
        f'@font-face{{font-family:JBM;font-weight:400;src:url(data:font/woff2;base64,{lat}) format("woff2");'
        "unicode-range:U+0000-00FF,U+2000-206F,U+20AC,U+2190-21FF;}"
    )
    if cyrillic:
        cyr = b64("mono-cyrillic.woff2")
        faces += (
            f'@font-face{{font-family:JBM;font-weight:400;src:url(data:font/woff2;base64,{cyr}) format("woff2");'
            "unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116;}"
        )
    return (
        "<style>" + faces + "text{font-family:JBM,ui-monospace,monospace}" + "</style>"
    )


def text(
    x: float,
    y: float,
    value: str,
    size: float = 14,
    fill: str = TEXT,
    weight: int = 400,
    anchor: str = "start",
    spacing: float = 0,
    opacity: float = 1,
) -> str:
    extra = f' letter-spacing="{spacing}"' if spacing else ""
    op = f' opacity="{opacity}"' if opacity != 1 else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}"'
        f' font-weight="{weight}" text-anchor="{anchor}"{extra}{op}>{esc(value)}</text>'
    )


def frame(
    width: int,
    height: int,
    title: str,
    inner: str,
    cut: int = 14,
    cyrillic: bool = True,
) -> str:
    path = (
        f"M0 0 H{width - cut} L{width} {cut} V{height} "
        f"H{cut} L0 {height - cut} Z"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">'
        f"<title>{esc(title)}</title>"
        + style(cyrillic)
        + f'<path d="{path}" fill="{PANEL}" stroke="{LINE}" stroke-width="1"/>'
        + inner
        + "</svg>"
    )


def button(label: str, url: str, width: int = 272, height: int = 52) -> str:
    """A wide link panel: same chamfer and palette as the cards, arrow included."""
    size = 15
    baseline = height / 2 + size * 0.35
    inner = (
        f'<text x="{width / 2:.1f}" y="{baseline:.1f}" font-size="{size}" fill="{TEXT}" '
        f'text-anchor="middle" letter-spacing="0.5">{esc(label)} '
        f'<tspan fill="{AMBER}">↗</tspan></text>'
    )
    return frame(width, height, f'{label} — {url}', inner, cut=12, cyrillic=False)


def label(x: float, y: float, value: str, fill: str = AMBER, size: float = 12) -> str:
    return text(x, y, value, size=size, fill=fill, spacing=1.4)


def rule(x1: float, y: float, x2: float) -> str:
    return f'<path d="M{x1} {y} H{x2}" stroke="{LINE}" stroke-width="1"/>'


def chip(x: float, y: float, value: str, size: float = 12) -> tuple[str, float]:
    pad = 10
    w = tw(value, size) + pad * 2
    h = size + 12
    svg = (
        f'<path d="M{x} {y} H{x + w - 4} L{x + w} {y + 4} V{y + h} H{x + 4} '
        f'L{x} {y + h - 4} Z" fill="none" stroke="{LINE}" stroke-width="1"/>'
        + text(x + pad, y + h - 7, value, size=size, fill=MUTED)
    )
    return svg, w


def sphere(cx: float, cy: float, radius: float, cols: int = 11) -> str:
    """ASCII ball lit from the upper left, same idea as the site's orb."""
    step = 2 * radius / cols
    size = step * 0.92
    parts = [
        f'<circle cx="{cx}" cy="{cy}" r="{radius * 1.18:.1f}" fill="none" '
        f'stroke="{LINE}" stroke-width="1" stroke-dasharray="2 6"/>'
    ]
    rows = cols
    for j in range(rows):
        for i in range(cols):
            nx = (i + 0.5) / cols * 2 - 1
            ny = (j + 0.5) / rows * 2 - 1
            r2 = nx * nx + ny * ny
            if r2 > 0.94:
                continue
            nz = math.sqrt(max(0.0, 1 - r2))
            light = -0.42 * nx - 0.52 * ny + 0.72 * nz
            b = max(0.0, min(1.0, light))
            ch = RAMP[min(len(RAMP) - 1, int(b * (len(RAMP) - 1) + 0.0001))]
            if ch == " ":
                continue
            x = cx - radius + (i + 0.5) * step
            y = cy - radius + (j + 0.78) * step
            parts.append(
                f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{AMBER}" '
                f'opacity="{0.2 + 0.75 * b:.2f}" text-anchor="middle">{esc(ch)}</text>'
            )
    return "".join(parts)


def hero(copy: dict, login: str, year: int) -> str:
    w, h = 840, 250
    strip = 34
    inner = [
        rule(0, strip, 840),
        text(24, 22, f"{login}@github", 11.5, MUTED, spacing=0.8),
        text(816, 22, "PROFILE // CORE", 11.5, MUTED, anchor="end", spacing=0.8),
        label(24, 72, "// hello_world"),
        text(24, 132, copy.get("name", login), 54, TEXT, weight=700),
        text(24, 162, clip(copy.get("subtitle", ""), 15, 520), 15, MUTED),
        sphere(700, 138, 62),
        text(816, 228, f"© {year}", 11, DIM, anchor="end", spacing=0.6),
    ]
    x = 24
    for item in copy.get("chips", []):
        svg, cw = chip(x, 186, item.get("label", ""), 12)
        inner.append(svg)
        x += cw + 8
    return frame(w, h, f'{copy.get("greeting", "")} {copy.get("name", login)}'.strip(), "".join(inner))


def about(copy: dict) -> str:
    items = copy.get("items", [])
    h = 70 + len(items) * 30
    inner = [label(24, 38, "// about")]
    for i, item in enumerate(items):
        y = 76 + i * 30
        inner.append(text(24, y, ">", 14, AMBER))
        inner.append(text(48, y, clip(item.get("label", ""), 15, 720), 15, TEXT))
    return frame(840, h, copy.get("title", "About"), "".join(inner))


def stack(copy: dict) -> str:
    groups = copy.get("groups", [])
    h = 58 + len(groups) * 46
    inner = [label(24, 38, "// stack")]
    for gi, group in enumerate(groups):
        y = 64 + gi * 46
        inner.append(text(24, y + 16, clip(group.get("title", "").lower(), 11, 80), 11, MUTED, spacing=0.8))
        x = 118
        for item in group.get("items", []):
            svg, cw = chip(x, y, item.get("label", ""), 12)
            inner.append(svg)
            x += cw + 8
    return frame(840, h, copy.get("title", "Tech stack"), "".join(inner))


def project(repo: dict, index: int, empty: str) -> str:
    w, h = 412, 140
    name = repo.get("name", "")
    desc = repo.get("description") or empty
    lang = repo.get("language") or ""
    inner = [
        label(20, 30, "// project"),
        text(392, 30, f"{index:02d}", 12, DIM, anchor="end"),
        text(20, 64, clip(name, 22, 300), 22, TEXT, weight=700),
        text(20, 94, clip(desc, 12.5, 372), 12.5, MUTED),
        rule(20, 108, 392),
        text(20, 128, clip(lang, 11.5, 200), 11.5, AMBER, spacing=0.6),
        text(392, 128, "↗", 13, AMBER, anchor="end"),
    ]
    return frame(w, h, name, "".join(inner))


def stats_block(data: dict, copy: dict) -> str:
    w, h = 840, 320
    inner = [label(24, 38, "// activity")]

    numbers = [
        (data.get("stars", 0), copy.get("stars", "Stars")),
        (data.get("contributions", 0), copy.get("contributions", "Contributions")),
        (data.get("repos", 0), copy.get("repos", "Repos")),
        (data.get("followers", 0), copy.get("followers", "Followers")),
    ]
    for i, (value, caption) in enumerate(numbers):
        x = 24 + i * 200
        inner.append(text(x, 92, f"{value:,}".replace(",", " "), 34, AMBER, weight=700))
        inner.append(text(x, 114, clip(caption.lower(), 11, 180), 11, MUTED, spacing=0.8))

    inner.append(rule(24, 138, 816))

    weeks = data.get("days", [])
    days = [d for week in weeks for d in week][-21:]
    days = [d if isinstance(d, dict) else {"c": 0} for d in days]
    peak = max([d.get("c", 0) for d in days] + [1])
    cell, gap = 18, 5
    gx, gy = 24, 186
    inner.append(text(24, 166, clip(copy.get("calendar", "Last 21 days").lower(), 11, 220), 11, MUTED, spacing=0.8))
    for i, day in enumerate(days):
        col, row = i % 7, i // 7
        level = day.get("c", 0) / peak
        fill = DIM if level == 0 else AMBER
        op = 0.35 + 0.65 * level
        inner.append(
            f'<rect x="{gx + col * (cell + gap)}" y="{gy + row * (cell + gap)}" '
            f'width="{cell}" height="{cell}" rx="2" fill="{fill}" opacity="{op:.2f}"/>'
        )

    langs = data.get("languages", [])[:4]
    total = sum(v for _, v in langs) or 1
    inner.append(text(300, 166, clip(copy.get("languages", "Languages").lower(), 11, 400), 11, MUTED, spacing=0.8))
    for i, (name, size_bytes) in enumerate(langs):
        y = gy + i * 28
        share = size_bytes / total
        inner.append(text(300, y + 12, clip(name, 11.5, 90), 11.5, TEXT))
        inner.append(f'<rect x="400" y="{y + 3}" width="340" height="8" fill="{DIM}" opacity="0.6"/>')
        inner.append(
            f'<rect x="400" y="{y + 3}" width="{340 * share:.1f}" height="8" fill="{AMBER}" opacity="0.85"/>'
        )
        inner.append(text(756, y + 12, f"{share * 100:.0f}%", 11, MUTED, anchor="end"))

    return frame(w, h, copy.get("title", "GitHub activity"), "".join(inner))


CACHE_FILE = TOOLS / "repo-cache.json"


def load_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def fetch_repo(login: str, name: str) -> dict:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-render"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"https://api.github.com/repos/{login}/{name}"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers=headers), timeout=30
            ) as r:
                d = json.load(r)
            meta = {"name": name, "description": d.get("description"), "language": d.get("language")}
            cache = load_cache()
            cache[name] = meta
            CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return meta
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
            if attempt == 2:
                print(f"  ! {name}: {exc} (using cache)", file=sys.stderr)
            else:
                print(f"  · {name}: retrying after {exc}", file=sys.stderr)
    cached = load_cache().get(name, {})
    return {
        "name": name,
        "description": cached.get("description"),
        "language": cached.get("language"),
    }


def write_readme(
    buttons: list[tuple[str, str, str]],
    projects: list[tuple[str, str, str]],
    files: dict[str, str],
) -> str:
    rows = []
    for i in range(0, len(projects), 2):
        cells = "&nbsp;".join(
            f'<a href="{url}"><img src="assets/{files[slug]}" width="49%" alt="{esc(title)}"></a>'
            for slug, url, title in projects[i : i + 2]
        )
        rows.append(f'<p align="center">{cells}</p>')

    links = "&nbsp;".join(
        f'<a href="{url}"><img src="assets/{files[slug]}" width="32.3%" alt="{esc(label)}"></a>'
        for slug, label, url in buttons
    )
    return f"""<div align="center">

<img src="assets/{files['hero']}" width="100%" alt="Bjork — C++, Rust, Python">

{links}

<img src="assets/{files['about']}" width="100%" alt="About">

<img src="assets/{files['stack']}" width="100%" alt="Tech stack">

{chr(10).join(rows)}

<img src="assets/{files['stats']}" width="100%" alt="GitHub activity">

</div>
"""


def main() -> int:
    profile = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    data_path = ROOT / ".profile" / "data.json"
    data = json.loads(data_path.read_text(encoding="utf-8")) if data_path.exists() else {}
    login = profile.get("login", "Bjork133")

    ASSETS.mkdir(exist_ok=True)
    year = 2026

    produced = {}

    produced["hero"] = hero(profile.get("hero", {}), login, year)
    produced["about"] = about(profile.get("about", {}))
    produced["stack"] = stack(profile.get("stack", {}))
    produced["stats"] = stats_block(data, profile.get("stats", {}))

    repos = profile.get("projects", {}).get("repos", [])
    overrides = profile.get("projects", {}).get("overrides", {})
    empty = profile.get("projects", {}).get("empty", "No description yet.")
    project_cards = []
    for i, name in enumerate(repos):
        meta = fetch_repo(login, name)
        override = overrides.get(name, {})
        meta.update({k: v for k, v in override.items() if v})
        slug = f"project-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}"
        produced[slug] = project(meta, i + 1, empty)
        project_cards.append((slug, f"https://github.com/{login}/{name}", meta.get("name", name)))

    socials = profile.get("socials", {}).get("items", [])
    buttons = []
    for item in socials:
        icon = (item.get("icon") or "").replace("brand:", "")
        label = item.get("label") or icon or "link"
        url = item.get("url") or ""
        slug = "btn-" + re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
        buttons.append((slug, label, url))
    buttons.append(("btn-site", "site", "https://bjork133.github.io"))

    for slug, label, url in buttons:
        gap = 12
        width = (840 - gap * (len(buttons) - 1)) // len(buttons)
        produced[slug] = button(label, url, width=width)

    # content hashes in the names: GitHub serves /raw assets from a long cache,
    # so a changed card must change its URL or visitors keep the old picture
    files = {}
    for slug, svg in produced.items():
        digest = hashlib.sha1(svg.encode("utf-8")).hexdigest()[:8]
        name = f"{slug}-{digest}.svg"
        files[slug] = name
        (ASSETS / name).write_text(svg, encoding="utf-8")

    keep = set(files.values())
    for old in ASSETS.iterdir():
        if old.suffix == ".svg" and old.name not in keep:
            old.unlink()

    (ROOT / "README.md").write_text(
        write_readme(buttons, project_cards, files), encoding="utf-8"
    )
    print(f"wrote {len(produced)} cards and README.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
