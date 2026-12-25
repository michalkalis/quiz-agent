"""App-state illustrations (#254 step 254.15): drawings for app screens that carry only text.

Same recipe as ../start-setup/export_final.py: one accent shape at 90 % over white plus a navy
overprint, slightly off register, flattened to plain solid colours (no blend modes) so the
SVG -> PDF conversion and iOS rendering are exact. Roles: A = accent shape, B/H/C = navy fills,
L = navy open lines with round ends.

    uv run --no-project --with svglib --with reportlab python export.py <out-dir>
writes <name>.svg / <name>-dark.svg / .pdf and preview.html.
"""
import os
import sys

NAVY = (0x1E, 0x24, 0x60)
PALE = (0xF4, 0xEF, 0xE8)
SHIFT = (2.5, 2.0)
DASH = {"stroke-dasharray": "4.5 6"}

SCENES = {
    # "No packs yet": a pack card, and beside it the dashed place for the first one you create.
    "packs_empty": [
        ("rect", "A", {"x": 16, "y": 12, "width": 34, "height": 48, "rx": 6, "transform": "rotate(-8 33 36)"}),
        ("rect", "B", {"x": 22, "y": 20, "width": 22, "height": 6, "rx": 3, "transform": "rotate(-8 33 36)"}),
        ("rect", "L", {"x": 50, "y": 12, "width": 32, "height": 48, "rx": 6, "transform": "rotate(5 66 36)", **DASH}),
        ("path", "L", {"d": "M66 29 V43 M59 36 H73"}),
    ],
    # "Sign in to see your packs": the pack card and the key that opens it.
    "packs_signin": [
        ("rect", "A", {"x": 12, "y": 12, "width": 34, "height": 48, "rx": 6, "transform": "rotate(-8 29 36)"}),
        ("rect", "B", {"x": 18, "y": 20, "width": 22, "height": 6, "rx": 3, "transform": "rotate(-8 29 36)"}),
        ("circle", "H", {"cx": 50, "cy": 45, "r": 9}),
        ("path", "L", {"d": "M57 40 L82 21 M73 27.8 L76 31.8 M79 23.3 L82 27.3"}),
    ],
    # "Couldn't load your packs": the pack's plug pulled out of the socket.
    "packs_offline": [
        ("rect", "A", {"x": 6, "y": 14, "width": 32, "height": 46, "rx": 6, "transform": "rotate(-6 22 37)"}),
        ("path", "L", {"d": "M30 37 H42"}),
        ("rect", "H", {"x": 42, "y": 29, "width": 12, "height": 16, "rx": 3}),
        ("path", "L", {"d": "M54 33 H59 M54 41 H59"}),
        ("rect", "H", {"x": 74, "y": 26, "width": 10, "height": 22, "rx": 3}),
        ("path", "L", {"d": "M84 37 H90"}),
        ("path", "L", {"d": "M65 22 L63 16 M68 52 L70 58"}),
    ],
    # "No one has finished this quiz yet": the link flew off, the podium is still empty.
    "results_waiting": [
        ("path", "A", {"d": "M10 63 V48 Q10 45 13 45 H34 V36 Q34 33 37 33 H59 Q62 33 62 36 V51 H83 Q86 51 86 54 V63 "
                            "Q86 66 83 66 H13 Q10 66 10 63 Z"}),
        ("path", "L", {"d": "M14 34 Q22 16 50 17", **DASH}),
        ("path", "H", {"d": "M54 16 L84 5 L74 28 L68 20 Z"}),
        ("path", "L", {"d": "M84 5 L68 20 V27"}),
    ],
}
FINAL = [("packs-empty", "packs_empty", "#2C45F5"), ("packs-signin", "packs_signin", "#7A5CFF"), ("packs-offline", "packs_offline", "#FF6B2C"),
         ("results-waiting", "results_waiting", "#E0A800")]
DARK_COLOUR = {"packs-empty": "#7D93FF"}  # as in start-setup: the app blue sinks into the dark page


def attrs(d):
    return " ".join(f'{k}="{v}"' for k, v in d.items())


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def hexc(c):
    return "#" + "".join(f"{round(v):02X}" for v in c)


def over(top, bottom, alpha):
    return tuple(t * alpha + b * (1 - alpha) for t, b in zip(top, bottom))


def mult(a, b):
    return tuple(x * y / 255 for x, y in zip(a, b))


def build(scene, colour, uid="", dark=False):
    """Copy of start-setup/export_final.build. dark=True: ink on the background turns pale."""
    white = (255, 255, 255)
    acc = over(rgb(colour), white, .9)
    sec_white = over(NAVY, white, .88)
    sec_acc = over(mult(NAVY, acc), acc, .88)
    sec_sec = over(mult(NAVY, sec_acc), sec_acc, .88)
    line_white, line_acc, line_sec = NAVY, mult(NAVY, acc), mult(NAVY, sec_acc)
    if dark:
        acc = rgb(colour)
        sec_white = line_white = PALE
    els = SCENES[scene]
    clip_a = "".join(f"<{k} {attrs(a)}/>" for k, r, a in els if r == "A")
    out, clips, fills = [], [f'<clipPath id="{uid}a">{clip_a}</clipPath>'], []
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
    return (f'<svg viewBox="0 0 96 72" width="96" height="72" xmlns="http://www.w3.org/2000/svg">'
            f'<defs>{"".join(clips)}</defs>{"".join(out)}</svg>')


def to_pdf(svg_path):
    from reportlab.graphics import renderPDF
    from svglib.svglib import svg2rlg
    renderPDF.drawToFile(svg2rlg(svg_path), svg_path[:-4] + ".pdf")


if __name__ == "__main__":
    OUT = sys.argv[1]
    os.makedirs(OUT, exist_ok=True)
    cells = dcells = ""
    for name, scene, colour in FINAL:
        for dark in (False, True):
            uid = name.replace("-", "")[:6] + ("d" if dark else "")
            svg = build(scene, DARK_COLOUR.get(name, colour) if dark else colour, uid, dark)
            path = f"{OUT}/{name}{'-dark' if dark else ''}.svg"
            open(path, "w").write(svg)
            to_pdf(path)
            big = svg.replace('width="96" height="72"', 'width="384" height="288"', 1)
            if dark:
                dcells += f'<td style="background:#1C1D23;padding:12px">{big}</td>'
            else:
                cells += f'<td style="background:#fff;padding:12px">{big}</td>'
    open(os.path.join(OUT, "preview.html"), "w").write(
        f'<meta charset="utf-8"><body style="background:#888;margin:0"><table cellspacing="0">'
        f'<tr>{cells}</tr><tr>{dcells}</tr></table></body>')
