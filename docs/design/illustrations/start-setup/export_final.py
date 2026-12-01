"""Final start-setup illustrations: two-colour print look flattened to plain solid colours
(no blend modes, so SVG -> PDF conversion and iOS rendering are exact)."""
import os, sys
import draw2
from draw import attrs

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
NAVY = (0x1E, 0x24, 0x60)
FINAL = [("classic", "one", "#FF6B2C"), ("kids", "kids", "#E0A800"), ("multiplayer", "multi", "#7A5CFF"), ("timed", "fast", "#E8317F"),
         ("relaxed", "calm_drink", "#2C45F5"), ("voice", "voice", "#16B386"), ("quiet", "quiet", "#6B7280")]
SHIFT = (2.5, 2.0)
DARK_COLOUR = {"relaxed": "#7D93FF"}  # brighter on dark backgrounds, the app blue sinks into it


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def hexc(c):
    return "#" + "".join(f"{round(v):02X}" for v in c)


def over(top, bottom, alpha):
    return tuple(t * alpha + b * (1 - alpha) for t, b in zip(top, bottom))


def mult(a, b):
    return tuple(x * y / 255 for x, y in zip(a, b))


PALE = (0xF4, 0xEF, 0xE8)


def build(scene, colour, uid="", dark=False):
    """dark=True: for dark backgrounds. Ink that lands on the background turns pale; ink on the colour shape stays as in light."""
    white = (255, 255, 255)
    acc = over(rgb(colour), white, .9)
    sec_white = over(NAVY, white, .88)
    sec_acc = over(mult(NAVY, acc), acc, .88)
    sec_sec = over(mult(NAVY, sec_acc), sec_acc, .88)
    line_white, line_acc, line_sec = NAVY, mult(NAVY, acc), mult(NAVY, sec_acc)
    if dark:
        acc = rgb(colour)
        sec_white = line_white = PALE
    els = draw2.S[scene]
    clipA = "".join(f"<{k} {attrs(a)}/>" for k, r, a in els if r == "A")
    out, clips, fills = [], [f'<clipPath id="{uid}a">{clipA}</clipPath>'], []
    for kind, role, a in els:
        if role == "A":
            out.append(f'<{kind} {attrs(a)} fill="{hexc(acc)}"/>')
    n = 0
    for kind, role, a in els:
        if role == "A":
            continue
        a3 = dict(a)
        a3["transform"] = (a.get("transform", "") + f" translate({SHIFT[0]} {SHIFT[1]})").strip()
        if role == "L":
            st = 'fill="none" stroke="{c}" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"'
            cols = (line_white, line_acc, line_sec)
        else:
            st = 'fill="{c}"'
            cols = (sec_white, sec_acc, sec_sec)
        el = f"<{kind} {attrs(a3)} " + st + "/>"
        out.append(el.format(c=hexc(cols[0])))
        out.append(f'<g clip-path="url(#{uid}a)">' + el.format(c=hexc(cols[1])) + "</g>")
        for cid in fills:
            out.append(f'<g clip-path="url(#{cid})">' + el.format(c=hexc(cols[2])) + "</g>")
        if role != "L":
            n += 1
            cid = f"{uid}s{n}"
            clips.append(f'<clipPath id="{cid}"><{kind} {attrs(a3)}/></clipPath>')
            fills.append(cid)
    return f'<svg viewBox="0 0 96 72" width="96" height="72" xmlns="http://www.w3.org/2000/svg"><defs>{"".join(clips)}</defs>{"".join(out)}</svg>'


cells = dcells = ""
for name, scene, colour in FINAL:
    svg = build(scene, colour, name[:2])
    open(f"{OUT}/setup-{name}.svg", "w").write(svg)
    cells += f'<td style="background:#fff;border-radius:14px;padding:8px">{svg}</td>'
    dsvg = build(scene, DARK_COLOUR.get(name, colour), name[:2] + "d", dark=True)
    open(f"{OUT}/setup-{name}-dark.svg", "w").write(dsvg)
    dcells += f'<td style="padding:8px">{dsvg}</td>'
cells2 = cells.replace("background:#fff", "background:#F2F3F5")
open(os.path.join(OUT, "preview.html"), "w").write(
    f'<meta charset="utf-8"><body style="background:#1C1D23"><table cellspacing="8"><tr>{cells}</tr><tr>{cells2}</tr><tr>{dcells}</tr></table></body>')
