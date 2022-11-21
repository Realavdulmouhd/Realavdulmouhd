# profile card -> dark_mode.svg + light_mode.svg
# Abdulrahman Suleiman, 2022
#
# reads assets/ascii-art.txt (build_ascii.py) and card/stats.json
# (fetch_stats.py). left side is the portrait in a scanner frame, right side
# is me, the numbers, a year of activity, what I'm building, when I commit
# and what my code is written in.
#
# a few things I stick to in here:
#   - no number is typed by hand. if it's not in stats.json it shows a dash
#   - private repos get counted, never named
#   - every mono line has textLength so Consolas, Menlo and DejaVu all land
#     on the same grid and nothing spills out of the frame
#   - animations only hide things until their moment, so a viewer without
#     SMIL still sees the finished card
#
#   python tools/build_card.py


from __future__ import annotations

import base64
import datetime as dt
import html
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CARD = ROOT / "card"        # everything the workflow makes; lives on the card branch
STATS = CARD / "stats.json"

MONO = "'Plex Mono',Consolas,'Cascadia Mono','SF Mono',Menlo,'DejaVu Sans Mono','Liberation Mono',monospace"
SANS = "'Plex Sans','Segoe UI','SF Pro Display',-apple-system,'Helvetica Neue','DejaVu Sans',Arial,sans-serif"
FONTS = ROOT / "assets" / "fonts"   # IBM Plex, cut down to ASCII (OFL, see OFL.txt)
ADVANCE = 0.6               # em per monospace glyph, enforced by textLength
CELL_ASPECT = 0.54          # must match build_ascii.CELL_ASPECT

W = 1200
PAD = 28
HEAD = 46
SCAN_W = 400                # scanner frame width
SCAN_PAD = 16
GAP = 36
RX = 14

# graphite and paper, with one colour per job instead of one colour for everything:
# blue = frame and role, green = activity, violet = face lock and hours,
# gold = peaks, coral = only the two "live" dots
THEMES = {
    "dark": {
        "bg": "#0f1012", "panel": "#16181b", "line": "#262a2f", "text": "#ecebe6",
        "muted": "#9a9993", "faint": "#3c4046",
        "blue": "#8fb0e8", "green": "#8cc492", "violet": "#b4a0f0", "gold": "#e2b96a", "live": "#ff8a5b",
        "add": "#8cc492", "del": "#ef7d92", "art": "#ecebe6", "scan": "#f2f5fb",
    },
    "light": {
        "bg": "#f7f7f5", "panel": "#efefec", "line": "#dcdcd6", "text": "#16181b",
        "muted": "#5e6066", "faint": "#c4c5c0",
        "blue": "#23457f", "green": "#2d6a4f", "violet": "#5b3f9e", "gold": "#8a5a00", "live": "#c9532d",
        "add": "#2d6a4f", "del": "#a3243d", "art": "#1b1d20", "scan": "#23457f",
    },
}

NAME = "Abdulrahman Suleiman"
ROLE = "AI SECURITY RESEARCH  /  SOFTWARE ENGINEER"
BIO = (
    "I build software and study what happens when its assumptions fail:",
    "adversarial ML, intrusion detection and biometric authentication.",
)

# one line each, from each repo's own README
PROJECTS = [
    ("SentinelAI", "C++ / Python", "Flow-level intrusion detection, tested off its training data"),
    ("AegisEye", "Python", "Access control that weighs face, eye and voice evidence"),
    ("Allo", "TypeScript", "Offline Quran app that follows recitation word by word"),
    ("RemindAm", "Dart", "Credit book for small shops, with WhatsApp reminders"),
]

PROFILE = [
    ("focus", "adversarial ML, secure systems"),
    ("stack", "FastAPI, Next.js, Flutter, Docker"),
    ("speaks", "English, Hausa, Arabic"),
    ("machines", "HP OmniBook Ultra, MacBook Pro"),
    ("os", "Ubuntu"),
    ("on github", "since 2018, this account 2022"),
]
ACCOUNT_YEAR = 2022         # same as fetch_stats.FIRST_YEAR
WAT = dt.timedelta(hours=1)

# when things show up, in seconds
T_LOCK = 0.55               # brackets snap in
T_REVEAL = 2.6              # curtain is all the way down
T_SWEEP = 5.0               # one up-and-down of the scan line


def font_css(*faces: tuple[str, str, int]) -> str:
    # fonts go inside the svg as data: urls. github shows README svgs as
    # plain images, which can't fetch anything, so this is the only way
    # everyone sees the same type
    rules = []
    for family, file, weight in faces:
        data = base64.b64encode((FONTS / file).read_bytes()).decode()
        rules.append(f"@font-face{{font-family:'{family}';font-weight:{weight};"
                     f"src:url(data:font/woff2;base64,{data}) format('woff2');}}")
    return "".join(rules)


CARD_FONTS = (("Plex Mono", "plex-mono-400.woff2", 400), ("Plex Mono", "plex-mono-500.woff2", 500),
              ("Plex Sans", "plex-sans-400.woff2", 400), ("Plex Sans", "plex-sans-600.woff2", 600))


def esc(s: str) -> str:
    return html.escape(str(s), quote=False)


def num(n) -> str:
    return f"{n:,}" if isinstance(n, int) else "--"


def mono(x: float, y: float, s: str, size: float, fill: str, anchor: str = "start",
         spacing: float = 0.0, extra: str = "") -> str:
    # width is pinned, whatever mono font the viewer ends up with
    adv = size * ADVANCE + spacing
    length = len(s) * adv - spacing
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-family="{MONO}" font-size="{size:g}" fill="{fill}" '
            f'text-anchor="{anchor}" textLength="{length:.2f}" lengthAdjust="spacingAndGlyphs"{extra}>'
            f'{esc(s)}</text>')


def fade(begin: float, dur: float = 0.45, rise: float = 6) -> str:
    # hidden until `begin`, then fades in and rises `rise` px
    end = begin + dur
    k = begin / end
    return (f'<animate attributeName="opacity" values="0;0;1" keyTimes="0;{k:.4f};1" dur="{end:.3f}s" fill="freeze"/>'
            f'<animateTransform attributeName="transform" type="translate" values="0 {rise};0 {rise};0 0" '
            f'keyTimes="0;{k:.4f};1" dur="{end:.3f}s" fill="freeze" calcMode="spline" '
            f'keySplines="0 0 1 1;0.2 0.7 0.2 1"/>')


def load_stats() -> dict:
    return json.loads(STATS.read_text(encoding="utf-8")) if STATS.exists() else {}


def load_art() -> list[str]:
    lines = [l.rstrip() for l in (ROOT / "assets" / "ascii-art.txt").read_text(encoding="utf-8").split("\n")]
    while lines and not lines[-1].strip():
        lines.pop()
    if not any(l.strip() for l in lines):
        raise SystemExit("assets/ascii-art.txt is empty (tools/build_ascii.py makes it)")
    return lines


# --- left: portrait ---------------------------------------------------------
def head_box(art: list[str]) -> tuple[int, int, int, int]:
    # rows above the shoulders: where the drawing still starts well in from
    # the left edge. -> (first col, first row, last col, last row)
    rows = [i for i, l in enumerate(art) if len(l) - len(l.lstrip()) > 3]
    rows = [i for i in rows if i <= rows[0] + 40]
    last = rows[-1]
    while last > rows[0] and len(art[last]) - len(art[last].lstrip()) < 10:
        last -= 1                                # neck widens into the collar here
    lefts = [len(art[i]) - len(art[i].lstrip()) for i in range(rows[0], last + 1)]
    rights = [len(art[i]) for i in range(rows[0], last + 1)]
    return min(lefts), rows[0], max(rights), last


def scanner(c: dict, art: list[str], x0: float, y0: float) -> tuple[str, float]:
    cols = max(len(l) for l in art)
    cell = (SCAN_W - 2 * SCAN_PAD) / cols
    font = cell / ADVANCE
    line = cell / CELL_ASPECT
    art_h = len(art) * line
    h = art_h + 2 * SCAN_PAD + 22
    ax = x0 + SCAN_PAD
    ay = y0 + SCAN_PAD
    first = ay + line * 0.78

    text = "\n".join(
        f'<text x="{ax:.2f}" y="{first + i * line:.2f}" textLength="{len(l) * cell:.2f}" '
        f'lengthAdjust="spacingAndGlyphs">{esc(l)}</text>'
        for i, l in enumerate(art)
    )

    # curtain: a mask that drops from above the frame. its bottom edge is a
    # soft fade, so the face gets shaded in instead of cut in
    fall = 90
    ctop = y0 - h - fall
    k = T_LOCK / T_REVEAL
    curtain = (
        f'<mask id="curtain" maskUnits="userSpaceOnUse" x="{x0}" y="{y0}" width="{SCAN_W}" height="{h:.2f}">'
        f'<rect x="{x0}" y="{y0}" width="{SCAN_W}" height="{h + fall:.2f}" fill="url(#curtainfade)">'
        f'<animate attributeName="y" values="{ctop:.2f};{ctop:.2f};{y0}" keyTimes="0;{k:.4f};1" '
        f'dur="{T_REVEAL:.3f}s" fill="freeze" calcMode="spline" keySplines="0 0 1 1;0.45 0 0.35 1"/></rect></mask>'
    )
    # bright line riding the curtain edge on the way down
    edge0, edge1 = ctop + h, y0 + h
    ride = (
        f'<rect x="{x0}" y="{edge1:.2f}" width="{SCAN_W}" height="1.6" fill="{c["scan"]}" opacity="0">'
        f'<animate attributeName="y" values="{edge0:.2f};{edge0:.2f};{edge1:.2f}" keyTimes="0;{k:.4f};1" '
        f'dur="{T_REVEAL:.3f}s" calcMode="spline" keySplines="0 0 1 1;0.45 0 0.35 1"/>'
        f'<animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;{k:.4f};{k + 0.02:.4f};0.9;1" '
        f'dur="{T_REVEAL:.3f}s"/></rect>'
    )

    # then the same sweep my AegisEye page has: a thin line going up and
    # down for good, eased at both ends
    top, bottom = ay - 4, ay + art_h + 4
    ease = "0.45 0 0.55 1;0.45 0 0.55 1"
    sweep = (
        f'<g opacity="0"><set attributeName="opacity" to="1" begin="{T_REVEAL:.3f}s"/>'
        f'<animateTransform attributeName="transform" type="translate" '
        f'values="0 {bottom:.2f};0 {top:.2f};0 {bottom:.2f}" keyTimes="0;0.5;1" dur="{T_SWEEP:.2f}s" '
        f'begin="{T_REVEAL:.3f}s" repeatCount="indefinite" calcMode="spline" keySplines="{ease}"/>'
        f'<rect x="{x0}" y="-16" width="{SCAN_W}" height="32" fill="url(#glow)"/>'
        f'<rect x="{x0 + 10}" y="-0.8" width="{SCAN_W - 20}" height="1.6" rx="0.8" fill="{c["scan"]}" opacity="0.9"/>'
        f'</g>'
    )

    # corner brackets snap in
    arm = 22
    corners = []
    for cx, cy, dx, dy in ((x0, y0, 1, 1), (x0 + SCAN_W, y0, -1, 1),
                           (x0, y0 + h, 1, -1), (x0 + SCAN_W, y0 + h, -1, -1)):
        d = f"M{cx:.2f} {cy + dy * arm:.2f}V{cy:.2f}H{cx + dx * arm:.2f}"
        corners.append(
            f'<path d="{d}" fill="none" stroke="{c["blue"]}" stroke-width="2.2" stroke-linecap="round">'
            f'<animateTransform attributeName="transform" type="translate" values="{-dx * 10} {-dy * 10};0 0" '
            f'dur="{T_LOCK:.3f}s" calcMode="spline" keySplines="0.2 0.7 0.2 1"/></path>'
        )

    # face lock, once the curtain is down. box comes from the drawing itself
    c0, r0, c1, r1 = head_box(art)
    fx0, fy0 = ax + (c0 - 1) * cell, ay + (r0 - 0.6) * line
    fx1, fy1 = ax + (c1 + 1) * cell, ay + (r1 + 1.2) * line
    a = 12
    lock = "".join(
        f'<path d="M{px:.2f} {py + sy * a:.2f}V{py:.2f}H{px + sx * a:.2f}"/>'
        for px, py, sx, sy in ((fx0, fy0, 1, 1), (fx1, fy0, -1, 1), (fx0, fy1, 1, -1), (fx1, fy1, -1, -1))
    )
    mx, my = (fx0 + fx1) / 2, (fy0 + fy1) / 2
    t = T_REVEAL + 0.15
    face = (
        f'<g fill="none" stroke="{c["violet"]}" stroke-width="1.6" stroke-linecap="round" opacity="0.85">'
        f'<animate attributeName="opacity" values="0;0;1;0.35;1;0.85" keyTimes="0;{t / (t + 0.7):.4f};'
        f'{(t + 0.2) / (t + 0.7):.4f};{(t + 0.35) / (t + 0.7):.4f};{(t + 0.5) / (t + 0.7):.4f};1" '
        f'dur="{t + 0.7:.3f}s" fill="freeze"/>'
        f'<g transform="translate({mx:.2f} {my:.2f})"><g>'
        f'<animateTransform attributeName="transform" type="scale" values="1.18;1.18;1" '
        f'keyTimes="0;{t / (t + 0.35):.4f};1" dur="{t + 0.35:.3f}s" fill="freeze" calcMode="spline" '
        f'keySplines="0 0 1 1;0.2 0.7 0.2 1"/>'
        f'<g transform="translate({-mx:.2f} {-my:.2f})">{lock}</g></g></g></g>'
    )

    caption_y = y0 + h - 13
    glyphs = sum(1 for l in art for ch in l if ch != " ")
    caption = mono(x0 + SCAN_PAD, caption_y, f"self-portrait, {glyphs:,} characters", 10.5, c["muted"])

    out = f"""{curtain}
<clipPath id="frame"><rect x="{x0}" y="{y0}" width="{SCAN_W}" height="{h:.2f}" rx="{RX}"/></clipPath>
<pattern id="dots" x="{x0}" y="{y0}" width="16" height="16" patternUnits="userSpaceOnUse">
<circle cx="8" cy="8" r="0.9" fill="{c['faint']}"/></pattern>
<rect x="{x0}" y="{y0}" width="{SCAN_W}" height="{h:.2f}" rx="{RX}" fill="{c['panel']}"/>
<g clip-path="url(#frame)">
<rect x="{x0}" y="{y0}" width="{SCAN_W}" height="{h:.2f}" fill="url(#dots)" opacity="0.7"/>
<g mask="url(#curtain)" fill="url(#artfill)" font-family="{MONO}" font-size="{font:.3f}">
{text}
</g>
{ride}
{sweep}
</g>
{face}
{''.join(corners)}
{caption}"""
    return out, h


# --- right side ---------------------------------------------------------------
def tile(c: dict, x: float, y: float, w: float, h: float, label: str, value: str,
         sub: list[tuple[str, str]], extra: str = "") -> str:
    big = 26 if len(value) <= 9 else 22
    return (f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h}" rx="10" fill="{c["panel"]}" '
            f'stroke="{c["line"]}"/>'
            + mono(x + 14, y + 22, label, 10, c["muted"], spacing=1.1)
            + f'<text x="{x + 14:.2f}" y="{y + 52:.2f}" font-family="{SANS}" font-size="{big}" '
              f'font-weight="600" fill="{c["text"]}">{esc(value)}</text>'
            + sub_text(x + 14, y + h - 12, w - 28, sub)
            + extra)


def sub_text(x: float, y: float, room: float, parts: list[tuple[str, str]]) -> str:
    # a caption made of coloured pieces, one space apart, shrunk a bit if it won't fit
    if not parts:
        return ""
    chars = sum(len(t) for t, _ in parts) + len(parts) - 1
    size = min(10.5, room / (chars * ADVANCE))
    out, cx = [], x
    for text, fill in parts:
        out.append(mono(cx, y, text, size, fill))
        cx += (len(text) + 1) * size * ADVANCE
    return "".join(out)


def split_ring(c: dict, cx: float, cy: float, public: int, total: int, begin: float) -> str:
    # public vs private as one ring: green for public, violet for the rest
    r, sw = 15, 5
    circ = 2 * math.pi * r
    pub = circ * public / total if total else 0
    ring = (f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r}" fill="none" stroke="{c["violet"]}" stroke-width="{sw}" '
            f'stroke-opacity="0.85"/>'
            f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r}" fill="none" stroke="{c["green"]}" stroke-width="{sw}" '
            f'stroke-dasharray="{pub:.2f} {circ:.2f}" transform="rotate(-90 {cx:.2f} {cy:.2f})">'
            f'<animate attributeName="stroke-dasharray" values="0 {circ:.2f};0 {circ:.2f};{pub:.2f} {circ:.2f}" '
            f'keyTimes="0;{begin / (begin + 0.8):.4f};1" dur="{begin + 0.8:.3f}s" fill="freeze"/></circle>')
    return f'<g>{fade(begin, 0.3, 0)}{ring}</g>'


def trace(c: dict, st: dict, x: float, y: float, w: float, h: float) -> str:
    weeks = st.get("weeks") or []
    label = mono(x + 14, y + 22, "WEEKLY ACTIVITY, LAST 52 WEEKS", 10, c["muted"], spacing=1.1)
    cur, best = st.get("streak"), st.get("streak_best")
    right = (f"streak {num(cur)}d   best {num(best)}d   {num(st.get('year_total'))} this year"
             if weeks else "waiting for first sync")
    head = label + mono(x + w - 14, y + 22, right, 10.5, c["gold"] if weeks else c["muted"], "end")
    box = f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h}" rx="10" fill="{c["panel"]}" stroke="{c["line"]}"/>'
    if not weeks:
        return box + head

    cx0, cx1 = x + 14, x + w - 14
    cy0, cy1 = y + 48, y + h - 24       # room above the tallest week for its label
    top = max(weeks) or 1
    n = len(weeks)
    pts = [(cx0 + (cx1 - cx0) * i / (n - 1), cy1 - (cy1 - cy0) * math.sqrt(v / top)) for i, v in enumerate(weeks)]
    # catmull-rom so it reads like a signal
    d = f"M{pts[0][0]:.2f} {pts[0][1]:.2f}"
    for i in range(n - 1):
        p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, n - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, min(cy1, p1[1] + (p2[1] - p0[1]) / 6))
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, min(cy1, p2[1] - (p3[1] - p1[1]) / 6))
        d += f"C{c1[0]:.2f} {c1[1]:.2f} {c2[0]:.2f} {c2[1]:.2f} {p2[0]:.2f} {p2[1]:.2f}"
    area = d + f"L{cx1:.2f} {cy1:.2f}L{cx0:.2f} {cy1:.2f}Z"
    length = sum(math.dist(pts[i], pts[i + 1]) for i in range(n - 1)) * 1.25

    # month ticks, counted from the first week
    ticks = []
    start = st.get("weeks_from")
    if start:
        d0 = dt.date.fromisoformat(start)
        seen = None
        for i in range(n):
            day = d0 + dt.timedelta(weeks=i)
            if day.month != seen and day.day <= 7:
                seen = day.month
                tx = pts[i][0]
                ticks.append(f'<path d="M{tx:.2f} {cy1:.2f}v4" stroke="{c["faint"]}"/>'
                             + mono(tx, cy1 + 15, day.strftime("%b").upper(), 9, c["muted"], "middle"))
    peak_i = max(range(n), key=lambda i: weeks[i])
    px, py = pts[peak_i]
    t0 = T_LOCK + 0.6
    return (box + head
            + f'<path d="M{cx0:.2f} {cy1:.2f}H{cx1:.2f}" stroke="{c["line"]}"/>'
            + "".join(ticks)
            + f'<path d="{area}" fill="url(#tracefill)">{fade(t0 + 0.9, 0.6, 0)}</path>'
            + f'<path d="{d}" fill="none" stroke="{c["green"]}" stroke-width="2" stroke-linejoin="round" '
              f'stroke-linecap="round" stroke-dasharray="{length:.1f}">'
              f'<animate attributeName="stroke-dashoffset" values="{length:.1f};{length:.1f};0" '
              f'keyTimes="0;{t0 / (t0 + 1.4):.4f};1" dur="{t0 + 1.4:.3f}s" fill="freeze" '
              f'calcMode="spline" keySplines="0 0 1 1;0.4 0 0.2 1"/></path>'
            + f'<g>{fade(t0 + 1.4, 0.3, 0)}<circle cx="{px:.2f}" cy="{py:.2f}" r="3.2" fill="{c["gold"]}"/>'
              + mono(px, py - 8, f"peak {weeks[peak_i]}", 9.5, c["gold"], "middle") + "</g>"
            + now_dot(c, *pts[-1], t0 + 1.4))


def now_dot(c: dict, x: float, y: float, begin: float) -> str:
    # this week, still being written
    return (f'<g>{fade(begin, 0.3, 0)}<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{c["live"]}"/>'
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="none" stroke="{c["live"]}">'
            f'<animate attributeName="r" values="3;10" dur="2s" begin="{begin:.2f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0.9;0" dur="2s" begin="{begin:.2f}s" repeatCount="indefinite"/>'
            f'</circle></g>')


def clock(c: dict, st: dict, x: float, y: float, w: float) -> str:
    # my commits by hour of day, Nigeria time
    hours = st.get("hours") or []
    out = [mono(x, y, "WHEN I COMMIT, WAT", 10, c["muted"], spacing=1.1)]
    if len(hours) != 24 or not any(hours):
        return "".join(out) + mono(x + w - 10, y, "waiting for first sync", 10.5, c["muted"], "end")
    top = max(hours)
    peak = hours.index(top)
    out.append(mono(x + w - 10, y, f"busiest around {peak:02d}:00", 10.5, c["gold"], "end"))
    step = (w - 10) / 24
    by0, bh = y + 8, 20
    t0 = T_LOCK + 1.2
    for hr, n in enumerate(hours):
        hgt = max(bh * n / top, 1.5)
        bx = x + hr * step
        col = c["gold"] if hr == peak else c["violet"]
        op = 1 if hr == peak else 0.3 + 0.7 * n / top
        end = t0 + hr * 0.025 + 0.4
        k = (end - 0.4) / end
        out.append(
            f'<rect x="{bx:.2f}" y="{by0 + bh - hgt:.2f}" width="{step - 3:.2f}" height="{hgt:.2f}" rx="1.5" '
            f'fill="{col}" fill-opacity="{op:.2f}">'
            f'<animate attributeName="height" values="0;0;{hgt:.2f}" keyTimes="0;{k:.4f};1" dur="{end:.3f}s" fill="freeze"/>'
            f'<animate attributeName="y" values="{by0 + bh:.2f};{by0 + bh:.2f};{by0 + bh - hgt:.2f}" '
            f'keyTimes="0;{k:.4f};1" dur="{end:.3f}s" fill="freeze"/></rect>')
    for hr in (0, 6, 12, 18):
        out.append(mono(x + hr * step, by0 + bh + 12, f"{hr:02d}", 9, c["muted"]))
    out.append(mono(x + w - 10 - 3, by0 + bh + 12, "24", 9, c["muted"], "end"))
    return "".join(out)


def languages_bar(c: dict, st: dict, x: float, y: float, w: float) -> tuple[str, float]:
    langs = st.get("languages") or []
    out = [mono(x, y, "CODE, BY BYTES", 10, c["muted"], spacing=1.1)]
    if not langs:
        return "".join(out) + mono(x, y + 20, "waiting for first sync", 10.5, c["muted"]), 28
    total = sum(l["bytes"] for l in langs) or 1
    top = langs[:4]
    rest = total - sum(l["bytes"] for l in top)
    parts = [(l["name"], l["color"], l["bytes"]) for l in top] + ([("Other", c["faint"], rest)] if rest > 0 else [])
    bx, by, bh = x, y + 10, 8
    clip = f'<clipPath id="langbar"><rect x="{bx}" y="{by}" width="{w:.2f}" height="{bh}" rx="4"/></clipPath>'
    segs, cx = [], bx
    for _, col, b in parts:
        sw = w * b / total
        segs.append(f'<rect x="{cx:.2f}" y="{by}" width="{max(sw - 1.5, 0):.2f}" height="{bh}" fill="{col}"/>')
        cx += sw
    out.append(clip + f'<g clip-path="url(#langbar)">{"".join(segs)}</g>')
    # legend, two a line
    ly = by + bh + 20
    for i, (name, col, b) in enumerate(parts):
        lx = x + (i % 2) * (w / 2)
        yy = ly + (i // 2) * 16
        label = f"{name} {100 * b / total:.1f}%"
        out.append(f'<circle cx="{lx + 4:.2f}" cy="{yy - 3.5:.2f}" r="3.5" fill="{col}"/>'
                   + mono(lx + 13, yy, label, 10.5, c["text"]))
    return "".join(out), (ly + ((len(parts) + 1) // 2) * 16) - y


def build(theme: str, today: dt.date) -> str:
    c = THEMES[theme]
    st = load_stats()
    art = load_art()

    x0, y0 = PAD, HEAD + PAD
    scan_svg, scan_h = scanner(c, art, x0, y0)
    H = round(y0 + scan_h + PAD)

    rx = x0 + SCAN_W + GAP
    rw = W - PAD - rx
    parts: list[str] = []

    # who
    y = y0 + 30
    parts.append(f'<g>{fade(T_LOCK + 0.1)}'
                 f'<text x="{rx}" y="{y}" font-family="{SANS}" font-size="34" font-weight="600" '
                 f'fill="{c["text"]}" letter-spacing="-0.5">{esc(NAME)}</text>'
                 + mono(rx, y + 26, ROLE, 12, c["blue"], spacing=1.6, extra=' font-weight="500"')
                 + "".join(f'<text x="{rx}" y="{y + 56 + i * 21}" font-family="{SANS}" font-size="15" '
                           f'fill="{c["muted"]}">{esc(t)}</text>' for i, t in enumerate(BIO))
                 + "</g>")

    # numbers
    y += 102
    tw, th, tg = (rw - 3 * 12) / 4, 80, 12
    repos, pub = st.get("repos"), st.get("repos_public")
    weeks = st.get("weeks") or []
    wa, wd = st.get("week_added"), st.get("week_deleted")

    contrib_sub = []
    if len(weeks) >= 2:
        diff = weeks[-1] - weeks[-2]
        contrib_sub = [("this week,", c["muted"]),
                       (f"{diff:+d} on last", c["add"] if diff > 0 else c["del"] if diff < 0 else c["muted"])]
    loc_sub = ([(f"+{num(wa)}", c["add"]), (f"-{num(wd)}", c["del"]), ("this week", c["muted"])]
               if isinstance(wa, int) else [])
    repo_sub, ring = [], ""
    if isinstance(repos, int) and isinstance(pub, int):
        repo_sub = [(f"{pub} public", c["green"])]
        if repos > pub:
            repo_sub.append((f"{repos - pub} private", c["violet"]))
        ring_x = rx + 3 * (tw + tg) + tw - 32
        ring = split_ring(c, ring_x, y + 38, pub, repos, T_LOCK + 0.7)

    tiles = [
        ("CONTRIBUTIONS", num(weeks[-1]) if weeks else num(None), contrib_sub, ""),
        ("COMMITS", num(st.get("commits")), [(f"since {ACCOUNT_YEAR}", c["muted"])], ""),
        ("LINES OF CODE", num(st.get("loc")), loc_sub, ""),
        ("REPOSITORIES", num(repos), repo_sub, ring),
    ]
    for i, (label, value, sub, extra) in enumerate(tiles):
        tx = rx + i * (tw + tg)
        parts.append(f'<g>{fade(T_LOCK + 0.25 + i * 0.08)}{tile(c, tx, y, tw, th, label, value, sub, extra)}</g>')

    # activity
    y += th + 14
    trace_h = 118
    parts.append(f'<g>{fade(T_LOCK + 0.55)}{trace(c, st, rx, y, rw, trace_h)}</g>')

    # building + profile
    y += trace_h + 26
    lw = rw * 0.54
    left = [mono(rx, y, "BUILDING", 10, c["muted"], spacing=1.1)]
    for i, (name, lang, desc) in enumerate(PROJECTS):
        tint = c[("blue", "violet", "green", "gold")[i % 4]]
        py = y + 26 + i * 38
        left.append(f'<g>{fade(T_LOCK + 0.75 + i * 0.07)}'
                    f'<path d="M{rx:.2f} {py - 11:.2f}v26" stroke="{tint}" stroke-width="2" stroke-linecap="round"/>'
                    f'<text x="{rx + 12:.2f}" y="{py:.2f}" font-family="{SANS}" font-size="15" font-weight="600" '
                    f'fill="{c["text"]}">{esc(name)}</text>'
                    + mono(rx + lw - 10, py, lang, 10.5, tint, "end")
                    + f'<text x="{rx + 12:.2f}" y="{py + 17:.2f}" font-family="{SANS}" font-size="12.5" '
                      f'fill="{c["muted"]}">{esc(desc)}</text></g>')
    parts.extend(left)
    parts.append(f'<g>{fade(T_LOCK + 1.1)}{clock(c, st, rx, y + 26 + len(PROJECTS) * 38 + 8, lw)}</g>')

    px0 = rx + lw + 18
    pw = rw - lw - 18
    right = [f'<g>{fade(T_LOCK + 0.85)}', mono(px0, y, "PROFILE", 10, c["muted"], spacing=1.1)]
    rows = list(PROFILE)
    latest = st.get("latest")
    if latest:
        rows.append(("last push", f"{latest['repo']}, {latest['date']}"))
    for i, (k, v) in enumerate(rows):
        ry = y + 24 + i * 17
        right.append(mono(px0, ry, k, 11, c["muted"]) + mono(px0 + 74, ry, v, 11, c["text"]))
    lang_y = y + 24 + len(rows) * 17 + 12
    bar, _ = languages_bar(c, st, px0, lang_y, pw)
    right.append(bar + "</g>")
    parts.extend(right)

    # header
    synced = st.get("updated")
    if synced:
        local = dt.datetime.fromisoformat(synced.replace("Z", "+00:00")) + WAT
        sync_txt = f"synced {local:%Y-%m-%d %H:%M} WAT, refreshes daily"
    else:
        sync_txt = "not synced yet"
    header = (
        f'<circle cx="{PAD + 5}" cy="{HEAD / 2}" r="4" fill="{c["live"]}"/>'
        f'<circle cx="{PAD + 5}" cy="{HEAD / 2}" r="4" fill="none" stroke="{c["live"]}">'
        f'<animate attributeName="r" values="4;11" dur="2.4s" repeatCount="indefinite"/>'
        f'<animate attributeName="opacity" values="0.8;0" dur="2.4s" repeatCount="indefinite"/></circle>'
        + mono(PAD + 18, HEAD / 2 + 4, "realavdulmouhd", 12, c["text"], extra=' font-weight="500"')
        + mono(PAD + 18 + 14 * 12 * ADVANCE + 8, HEAD / 2 + 4, "/ identity record", 12, c["muted"])
        + mono(W - PAD, HEAD / 2 + 4, sync_txt, 11, c["muted"], "end")
    )

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img"
     aria-label="Abdulrahman Suleiman: portrait rendered in ASCII, profile and GitHub activity">
<style>{font_css(*CARD_FONTS)} text {{ white-space: pre; }}</style>
<defs>
<linearGradient id="artfill" x1="0" y1="{y0}" x2="0" y2="{y0 + scan_h}" gradientUnits="userSpaceOnUse">
<stop offset="0" stop-color="{c['art']}"/><stop offset="0.66" stop-color="{c['art']}"/>
<stop offset="1" stop-color="{c['blue']}"/>
</linearGradient>
<linearGradient id="curtainfade" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="#fff"/><stop offset="{scan_h / (scan_h + 90):.4f}" stop-color="#fff"/>
<stop offset="1" stop-color="#000"/>
</linearGradient>
<linearGradient id="glow" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="{c['blue']}" stop-opacity="0"/>
<stop offset="0.5" stop-color="{c['blue']}" stop-opacity="0.22"/>
<stop offset="1" stop-color="{c['blue']}" stop-opacity="0"/>
</linearGradient>
<linearGradient id="tracefill" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="{c['green']}" stop-opacity="0.26"/>
<stop offset="1" stop-color="{c['green']}" stop-opacity="0"/>
</linearGradient>
</defs>
<rect width="{W}" height="{H}" rx="18" fill="{c['bg']}"/>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="18" fill="none" stroke="{c['line']}"/>
<path d="M{PAD} {HEAD}H{W - PAD}" stroke="{c['line']}"/>
{header}
{scan_svg}
{chr(10).join(parts)}
</svg>
"""


def main() -> None:
    today = dt.date.today()
    for theme in THEMES:
        CARD.mkdir(exist_ok=True)
        out = CARD / f"{theme}_mode.svg"
        out.write_text(build(theme, today), encoding="utf-8")
        print(f"wrote {out.name} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
