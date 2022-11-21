# the three buttons under the card -> link_<name>_<theme>.svg
# Abdulrahman Suleiman, 2022
#
# README images are plain <img>, nothing inside an svg can be clicked, so
# each button is its own image inside its own <a>. each one is a third of the
# card's width (README sets 33.3%) so the row lines up with the card edges.
# colours and fonts come from build_card.
#
#   python tools/build_links.py


from __future__ import annotations

from build_card import CARD, SANS, THEMES, W, font_css

GAP = 14
H = 68
SLOT = W / 3
BTN = (W - 2 * GAP) / 3

# icons on a 24 unit grid, drawn by hand for this card
ICONS = {
    # globe
    "portfolio": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 2.6 3.8 5.6 3.8 9s-1.2 6.4-3.8 9'
                 'c-2.6-2.6-3.8-5.6-3.8-9s1.2-6.4 3.8-9"/>',
    # "in" in a rounded square, my own strokes, not the official logo
    "linkedin": '<rect x="3" y="3" width="18" height="18" rx="5"/><path d="M8 11v6M8 7.6v.01M12 17v-6'
                'M12 13.4c0-1.6 1-2.6 2.4-2.6s2.1 1 2.1 2.6V17"/>',
    # envelope (the unread dot gets added in button())
    "email": '<rect x="3" y="6" width="15" height="12" rx="2.5"/><path d="M3.6 7.2l6.9 5.3 6.9-5.3"/>',
}

LINKS = (
    ("portfolio", "Portfolio", "green"),
    ("linkedin", "LinkedIn", "blue"),
    ("email", "Email", "violet"),
)


def button(theme: str, slot: int) -> str:
    c = THEMES[theme]
    name, label, tone = LINKS[slot]
    tint = c[tone]
    x = slot * GAP / 3                      # first one sits on the left edge, last on the right
    icon_cx = x + 34
    tx = x + 66
    dot = (f'<circle cx="{icon_cx + 9:.2f}" cy="{H / 2 - 7:.2f}" r="3.4" fill="{c["live"]}" '
           f'stroke="{c["panel"]}" stroke-width="1.6"/>') if name == "email" else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{SLOT:.3f}" height="{H}" viewBox="0 0 {SLOT:.3f} {H}"
     role="img" aria-label="{label}">
<style>{font_css(("Plex Sans", "plex-sans-600.woff2", 600))}</style>
<rect x="{x + 0.5:.3f}" y="0.5" width="{BTN - 1:.3f}" height="{H - 1}" rx="{H / 2 - 0.5}" fill="{c['panel']}" stroke="{c['line']}"/>
<circle cx="{icon_cx:.2f}" cy="{H / 2}" r="21" fill="{tint}" fill-opacity="0.14"/>
<g transform="translate({icon_cx - 12:.2f},{H / 2 - 12})" fill="none" stroke="{tint}" stroke-width="1.8"
   stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</g>
{dot}
<text x="{tx:.2f}" y="{H / 2 + 6}" font-family="{SANS}" font-size="17" font-weight="600" fill="{c['text']}">{label}</text>
<path d="M{x + BTN - 38:.2f} {H / 2 + 5}l9-9M{x + BTN - 35:.2f} {H / 2 - 4}h6v6" fill="none" stroke="{c['muted']}"
      stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""


def main() -> None:
    for theme in THEMES:
        for slot, (name, _, _) in enumerate(LINKS):
            CARD.mkdir(exist_ok=True)
            out = CARD / f"link_{name}_{theme}.svg"
            out.write_text(button(theme, slot), encoding="utf-8")
            print(f"wrote {out.name}")


if __name__ == "__main__":
    main()
