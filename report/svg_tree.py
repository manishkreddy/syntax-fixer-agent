"""Draw a proof_tree.Node as an SVG 'outline' tree that fits an A4 page width."""
from html import escape
import textwrap

STYLE = {  # fill, stroke, text colour
    "goal": ("#e8f0fe", "#1a56db", "#0b2a6f"),
    "ok": ("#f6f7f9", "#8a94a6", "#1f2933"),
    "fact": ("#e7f6ec", "#1e8449", "#0e4d27"),
    "fail": ("#fdecea", "#c0392b", "#7b1d14"),
    "empty": ("#1f2933", "#1f2933", "#ffffff"),
}
BADGE = {"goal": "QUERY", "fact": "FACT", "fail": "✗ FAIL", "empty": "□ CONTRADICTION", "ok": ""}


def render_svg(root, width=680, indent=22, title=""):
    CW, LH, NH = 6.3, 14, 12.5        # char width (11px mono), line heights
    items, y = [], 6
    if title:
        y += 4

    def place(n, depth, parent):
        nonlocal y
        x = depth * indent
        w = width - x - 2
        badge = BADGE.get(n.status, "")
        cols = max(20, int((w - 16 - (len(badge) * 6 + 16 if badge else 0)) / CW))
        main = textwrap.wrap(n.text, cols, break_on_hyphens=False) or [""]
        note = textwrap.wrap(n.note, int((w - 16) / 5.6), break_on_hyphens=False) if n.note else []
        h = 8 + len(main) * LH + len(note) * NH + 6
        me = {"x": x, "y": y, "w": w, "h": h, "main": main, "note": note, "st": n.status, "parent": parent}
        items.append(me)
        y += h + 7
        for c in n.children:
            place(c, depth + 1, me)

    place(root, 0, None)
    H = y + 2
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{H}" viewBox="0 0 {width} {H}" '
           f'font-family="DejaVu Sans Mono, Menlo, Consolas, monospace">']
    for it in items:   # connectors first
        p = it["parent"]
        if p:
            px = p["x"] + 9
            cy = it["y"] + min(16, it["h"] / 2)
            out.append(f'<path d="M{px},{p["y"] + p["h"]} L{px},{cy} L{it["x"]},{cy}" fill="none" stroke="#9aa5b1" stroke-width="1.2"/>')
    for it in items:
        fill, stroke, tc = STYLE.get(it["st"], STYLE["ok"])
        out.append(f'<rect x="{it["x"]}" y="{it["y"]}" width="{it["w"]}" height="{it["h"]}" rx="5" '
                   f'fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
        ty = it["y"] + 17
        for i, line in enumerate(it["main"]):
            out.append(f'<text x="{it["x"] + 8}" y="{ty}" font-size="11" font-weight="bold" fill="{tc}">{escape(line)}</text>')
            ty += LH
        note_col = "#d0d6de" if it["st"] == "empty" else "#52606d"
        for line in it["note"]:
            out.append(f'<text x="{it["x"] + 8}" y="{ty - 2}" font-size="9.6" fill="{note_col}">{escape(line)}</text>')
            ty += NH
        badge = BADGE.get(it["st"], "")
        if badge:
            bw = len(badge) * 6 + 10
            out.append(f'<rect x="{it["x"] + it["w"] - bw - 4}" y="{it["y"] + 4}" width="{bw}" height="13" rx="3" fill="{stroke}"/>'
                       f'<text x="{it["x"] + it["w"] - bw + 1}" y="{it["y"] + 14}" font-size="9" fill="#fff" '
                       f'font-family="Helvetica, Arial, sans-serif" font-weight="bold">{escape(badge)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def render_html(root):
    """Same tree as nested HTML boxes, so long trees break cleanly across pages."""
    def go(n):
        badge = BADGE.get(n.status, "")
        b = f'<span class="badge">{escape(badge)}</span>' if badge else ""
        note = f'<div class="tnote">{escape(n.note)}</div>' if n.note else ""
        kids = "".join(go(c) for c in n.children)
        kids = f'<div class="tkids">{kids}</div>' if kids else ""
        return f'<div class="tn"><div class="tbox {n.status}">{b}<div class="ttext">{escape(n.text)}</div>{note}</div>{kids}</div>'
    return f'<div class="tree">{go(root)}</div>'
