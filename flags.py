"""
flags.py — Small hand-drawn SVG flags for the language picker. Windows
can't render flag emoji, so these are drawn as simple vector images
(30x20 viewBox). A language is shown with the flag of the country most
associated with it; that's a visual shortcut, not a political statement.
"""
import math


def _star(cx, cy, r, color, rot=-90, inner=0.382):
    pts = []
    for i in range(10):
        rad = r if i % 2 == 0 else r * inner
        a = math.radians(rot + i * 36)
        pts.append(f"{cx + rad * math.cos(a):.2f},{cy + rad * math.sin(a):.2f}")
    return f'<polygon points="{" ".join(pts)}" fill="{color}"/>'


def _h(*colors):  # horizontal stripes
    n = len(colors)
    return "".join(f'<rect y="{20 * i / n:.3f}" width="30" height="{20 / n + 0.05:.3f}" fill="{c}"/>'
                   for i, c in enumerate(colors))


def _v(*colors):  # vertical stripes
    n = len(colors)
    return "".join(f'<rect x="{30 * i / n:.3f}" width="{30 / n + 0.05:.3f}" height="20" fill="{c}"/>'
                   for i, c in enumerate(colors))


def _nordic(bg, cross, inner=None):
    s = f'<rect width="30" height="20" fill="{bg}"/><path d="M11,0V20M0,10H30" stroke="{cross}" stroke-width="{5 if inner else 3.4}"/>'
    if inner:
        s += f'<path d="M11,0V20M0,10H30" stroke="{inner}" stroke-width="2.4"/>'
    return s


FLAGS = {
    "eng": ('<rect width="30" height="20" fill="#012169"/>'
            '<path d="M0,0 30,20M30,0 0,20" stroke="#fff" stroke-width="4"/>'
            '<path d="M0,0 30,20M30,0 0,20" stroke="#C8102E" stroke-width="1.4"/>'
            '<path d="M15,0V20M0,10H30" stroke="#fff" stroke-width="6"/>'
            '<path d="M15,0V20M0,10H30" stroke="#C8102E" stroke-width="3.4"/>'),
    "dan": _nordic("#C8102E", "#fff"),
    "swe": _nordic("#006AA7", "#FECC00"),
    "nor": _nordic("#BA0C2F", "#fff", "#00205B"),
    "fin": _nordic("#fff", "#002F6C"),
    "deu": _h("#000", "#DD0000", "#FFCE00"),
    "nld": _h("#AE1C28", "#fff", "#21468B"),
    "fra": _v("#0055A4", "#fff", "#EF4135"),
    "ita": _v("#009246", "#fff", "#CE2B37"),
    "spa": '<rect width="30" height="20" fill="#AA151B"/><rect y="5" width="30" height="10" fill="#F1BF00"/>',
    "por": ('<rect width="30" height="20" fill="#FF0000"/><rect width="12" height="20" fill="#006600"/>'
            '<circle cx="12" cy="10" r="3.6" fill="#FFE000"/><circle cx="12" cy="10" r="2.2" fill="#FF0000"/>'),
    "pol": _h("#fff", "#DC143C"),
    "ces": _h("#fff", "#D7141A") + '<polygon points="0,0 15,10 0,20" fill="#11457E"/>',
    "hun": _h("#CE2939", "#fff", "#477050"),
    "ell": (_h(*(["#0D5EAF", "#fff"] * 4 + ["#0D5EAF"])) +
            '<rect width="11.1" height="11.1" fill="#0D5EAF"/><path d="M5.55,0V11.1M0,5.55H11.1" stroke="#fff" stroke-width="2.2"/>'),
    "rus": _h("#fff", "#0039A6", "#D52B1E"),
    "ukr": _h("#0057B7", "#FFD700"),
    "tur": ('<rect width="30" height="20" fill="#E30A17"/><circle cx="11" cy="10" r="5" fill="#fff"/>'
            '<circle cx="12.3" cy="10" r="4" fill="#E30A17"/>' + _star(18, 10, 2.6, "#fff", rot=180)),
    "ara": ('<rect width="30" height="20" fill="#006C35"/>'
            '<path d="M8,13.5H22" stroke="#fff" stroke-width="1.2" stroke-linecap="round"/>'
            '<path d="M9,8.5c2-1.5 4,1.5 6,0s4,1.5 6,0" fill="none" stroke="#fff" stroke-width="1.2" stroke-linecap="round"/>'),
    "heb": ('<rect width="30" height="20" fill="#fff"/><rect y="2" width="30" height="3" fill="#0038B8"/>'
            '<rect y="15" width="30" height="3" fill="#0038B8"/>'
            '<polygon points="15,6.3 18.2,11.8 11.8,11.8" fill="none" stroke="#0038B8" stroke-width="0.9"/>'
            '<polygon points="15,13.7 18.2,8.2 11.8,8.2" fill="none" stroke="#0038B8" stroke-width="0.9"/>'),
    "hin": (_h("#FF9933", "#fff", "#138808") +
            '<circle cx="15" cy="10" r="2.6" fill="none" stroke="#000080" stroke-width="0.7"/>'
            '<circle cx="15" cy="10" r="0.6" fill="#000080"/>'),
    "tha": ('<rect width="30" height="20" fill="#A51931"/><rect y="3.33" width="30" height="13.34" fill="#F4F5F8"/>'
            '<rect y="6.67" width="30" height="6.66" fill="#2D2A4A"/>'),
    "vie": '<rect width="30" height="20" fill="#DA251D"/>' + _star(15, 10, 6, "#FFFF00"),
    "zho": ('<rect width="30" height="20" fill="#DE2910"/>' + _star(5, 5, 3, "#FFDE00") +
            _star(10, 2, 1, "#FFDE00", rot=-60) + _star(12, 4, 1, "#FFDE00", rot=-80) +
            _star(12, 7, 1, "#FFDE00", rot=-100) + _star(10, 9, 1, "#FFDE00", rot=-120)),
    "jpn": '<rect width="30" height="20" fill="#fff"/><circle cx="15" cy="10" r="6" fill="#BC002D"/>',
    "kor": ('<rect width="30" height="20" fill="#fff"/>'
            '<path d="M10,10a5,5 0 0 1 10,0z" fill="#CD2E3A"/><path d="M10,10a5,5 0 0 0 10,0z" fill="#0047A0"/>'
            '<path d="M10,10a2.5,2.5 0 0 0 5,0a2.5,2.5 0 0 1 5,0" fill="#CD2E3A"/>'
            '<g stroke="#000" stroke-width="0.9">'
            '<path d="M4,3.5l2.5,-1.8M4.6,4.4l2.5,-1.8M5.2,5.3l2.5,-1.8"/>'
            '<path d="M22.3,14.5l2.5,1.8M22.9,13.6l2.5,1.8M23.5,12.7l2.5,1.8"/>'
            '<path d="M22.3,5.5l2.5,-1.8M23.5,7.3l2.5,-1.8"/>'
            '<path d="M4,16.5l2.5,1.8M5.2,14.7l2.5,1.8"/></g>'),
}

# Generic "unknown language" tile: a simple globe.
GLOBE = ('<rect width="30" height="20" fill="#5b6478"/>'
         '<g fill="none" stroke="#fff" stroke-width="1"><circle cx="15" cy="10" r="6.5"/>'
         '<ellipse cx="15" cy="10" rx="2.8" ry="6.5"/><path d="M8.5,10H21.5M9.5,6.5H20.5M9.5,13.5H20.5"/></g>')


def flag_svg(code: str) -> str:
    body = FLAGS.get(code, GLOBE)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 20" width="30" height="20">{body}</svg>'
