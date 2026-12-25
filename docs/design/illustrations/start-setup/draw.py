"""Hand-drawn SVG scenes in several simple styles. Each scene is a list of
(kind, role, attrs): role A = primary shape, B = secondary, C = dark detail, L = open line."""

INK = "#111216"
PALE = "#F4EFE8"

CAR = "M8 54 V43 Q8 35 16 34 L24 33 L33 19 Q35 16 39 16 H61 Q65 16 67 19 L76 33 L84 35 Q90 36 90 43 V54 Z"
SCENES = {
    "one": [
        ("path", "A", {"d": CAR}),
        ("path", "B", {"d": "M31 32 L38 21 H62 L69 32 Z"}),
        ("circle", "C", {"cx": 43, "cy": 28, "r": 4.2}),
        ("circle", "C", {"cx": 57, "cy": 28, "r": 4.2}),
        ("circle", "W", {"cx": 28, "cy": 54, "r": 7.5}),
        ("circle", "W", {"cx": 70, "cy": 54, "r": 7.5}),
        ("path", "L", {"d": "M2 62 H12 M18 62 H22"}),
    ],
    "kids": [
        ("path", "A", {"d": "M16 64 Q16 40 35 40 Q54 40 54 64 Z"}),
        ("circle", "H", {"cx": 35, "cy": 23, "r": 11}),
        ("path", "A", {"d": "M56 64 Q56 49 68 49 Q80 49 80 64 Z"}),
        ("circle", "H", {"cx": 68, "cy": 37, "r": 7.5}),
        ("circle", "C", {"cx": 60, "cy": 31, "r": 2.6}),
        ("circle", "C", {"cx": 76, "cy": 31, "r": 2.6}),
        ("path", "L", {"d": "M84 16 l2 5 5 2 -5 2 -2 5 -2 -5 -5 -2 5 -2 Z"}),
    ],
    "multi": [
        ("rect", "A", {"x": 14, "y": 22, "width": 26, "height": 42, "rx": 5, "transform": "rotate(-9 27 43)"}),
        ("rect", "B", {"x": 18, "y": 28, "width": 18, "height": 26, "rx": 2, "transform": "rotate(-9 27 43)"}),
        ("rect", "A", {"x": 56, "y": 22, "width": 26, "height": 42, "rx": 5, "transform": "rotate(9 69 43)"}),
        ("rect", "B", {"x": 60, "y": 28, "width": 18, "height": 26, "rx": 2, "transform": "rotate(9 69 43)"}),
        ("circle", "C", {"cx": 48, "cy": 22, "r": 2.4}),
        ("path", "L", {"d": "M41 16 Q48 9 55 16 M36 10 Q48 -2 60 10"}),
    ],
    "fast": [
        ("rect", "C", {"x": 43, "y": 6, "width": 10, "height": 8, "rx": 2}),
        ("circle", "A", {"cx": 48, "cy": 40, "r": 24}),
        ("circle", "B", {"cx": 48, "cy": 40, "r": 16}),
        ("path", "L", {"d": "M48 40 L57 30"}),
        ("circle", "C", {"cx": 48, "cy": 40, "r": 2.6}),
        ("path", "L", {"d": "M8 28 H18 M3 40 H16 M8 52 H18"}),
    ],
    "calm": [
        ("path", "L", {"d": "M36 26 Q32 20 36 13 M46 26 Q42 20 46 13 M56 26 Q52 20 56 13"}),
        ("path", "L", {"d": "M64 40 Q76 40 76 48 Q76 56 63 56"}),
        ("path", "A", {"d": "M26 34 H66 V52 Q66 64 54 64 H38 Q26 64 26 52 Z"}),
        ("ellipse", "B", {"cx": 46, "cy": 40, "rx": 14, "ry": 3}),
        ("path", "L", {"d": "M16 66 H78"}),
    ],
    "voice": [
        ("rect", "A", {"x": 36, "y": 8, "width": 22, "height": 36, "rx": 11}),
        ("path", "L", {"d": "M28 34 Q28 54 47 54 Q66 54 66 34 M47 54 V64 M37 64 H57"}),
        ("path", "L", {"d": "M42 20 H52 M42 27 H52"}),
        ("path", "L", {"d": "M76 22 Q82 31 76 40 M84 15 Q94 31 84 47"}),
    ],
    "quiet": [
        ("rect", "A", {"x": 26, "y": 6, "width": 38, "height": 60, "rx": 8}),
        ("rect", "B", {"x": 31, "y": 13, "width": 28, "height": 40, "rx": 3}),
        ("circle", "C", {"cx": 45, "cy": 33, "r": 4}),
        ("path", "L", {"d": "M38 33 a7 7 0 0 1 14 0"}),
        ("path", "L", {"d": "M72 12 h9 l-9 10 h9 M78 30 h6 l-6 7 h6"}),
    ],
}


def attrs(d):
    return " ".join(f'{k}="{v}"' for k, v in d.items())


def el(kind, a, style):
    return f"<{kind} {attrs(a)} {style}/>"


def blob(accent, seed=0):
    shapes = ["M14 40 Q10 14 40 12 Q78 8 84 34 Q90 60 56 64 Q20 68 14 40 Z",
              "M10 36 Q16 10 46 14 Q86 16 86 40 Q84 66 48 64 Q8 62 10 36 Z",
              "M16 30 Q30 6 58 12 Q88 20 82 46 Q74 68 42 64 Q8 58 16 30 Z"]
    return f'<path d="{shapes[seed % 3]}" fill="{accent}" transform="translate(4 3)"/>'


def render(key, style, accent="#FF6B2C", second="#2C45F5", bg="#fff", seed=0):
    out = []
    sw = {"line": 2.6, "blob": 2.6, "sticker": 3.6}.get(style, 0)
    if style == "blob":
        out.append(blob(accent, seed))
    for kind, role, a in SCENES[key]:
        if style in ("line", "blob"):
            if role == "L":
                st = f'fill="none" stroke="{INK}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"'
            elif role == "C":
                st = f'fill="{INK}"'
            elif role == "W":
                st = f'fill="#fff" stroke="{INK}" stroke-width="{sw}"'
            else:
                st = f'fill="none" stroke="{INK}" stroke-width="{sw}" stroke-linejoin="round"'
        elif style == "sticker":
            fill = {"A": accent, "B": "#fff", "C": INK, "W": "#fff", "L": "none", "H": "#fff"}[role]
            st = f'fill="{fill}" stroke="{INK}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"'
        elif style == "geo":
            if role == "L":
                st = f'fill="none" stroke="{INK}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"'
            else:
                st = f'fill="{ {"A": accent, "B": PALE, "C": INK, "W": INK, "H": INK}[role] }"'
        elif style == "mono":
            if role == "L":
                st = f'fill="none" stroke="{INK}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"'
            else:
                st = f'fill="{ {"A": INK, "B": bg, "C": INK, "W": INK, "H": INK}[role] }"' + (f' stroke="{bg}" stroke-width="2.5"' if role == "W" else "")
        elif style == "riso":
            if role == "L":
                st = f'fill="none" stroke="{second}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" style="mix-blend-mode:multiply"'
            else:
                col = {"A": accent, "B": second, "C": second, "W": second, "H": second}[role]
                tr = ' transform-origin="0 0"'
                st = f'fill="{col}" fill-opacity=".88" style="mix-blend-mode:multiply"'
                if role in ("B", "C", "W", "H"):
                    a = dict(a)
                    a["transform"] = (a.get("transform", "") + " translate(2 2)").strip()
        out.append(el(kind, a, st))
    return f'<svg viewBox="0 0 96 72" width="100%" xmlns="http://www.w3.org/2000/svg" style="isolation:isolate">{"".join(out)}</svg>'


PIX = {
    "one": [
        "......................",
        "......##########......",
        ".....#oo#oooo#oo#.....",
        "....#ooo#oooo#ooo#....",
        "..##################..",
        ".####################.",
        ".####################.",
        ".###..##########..###.",
        "..#.oo.#......#.oo.#..",
        "....oo..........oo....",
        "......................",
    ],
    "kids": [
        "......................",
        "....####......##......",
        "...######....####.....",
        "...######....####.....",
        "....####......##......",
        "......................",
        "..########...oooooo...",
        ".##########.oooooooo..",
        ".##########.oooooooo..",
        ".##########.oooooooo..",
        "......................",
    ],
    "fast": [
        ".........####.........",
        "..........##..........",
        ".......########.......",
        "......##oooooo##......",
        ".##..##oooo#ooo##.....",
        ".....##ooo#oooo##.....",
        "..##.##oo##oooo##.....",
        ".....##oooooooo##.....",
        ".##...##oooooo##......",
        ".......########.......",
        "......................",
    ],
    "calm": [
        ".......#...#...#......",
        "........#...#...#.....",
        ".......#...#...#......",
        "......................",
        ".....############.....",
        ".....#oooooooooo###...",
        ".....#oooooooooo#.##..",
        ".....#oooooooooo#.##..",
        ".....#oooooooooo###...",
        "......##########......",
        "......................",
    ],
    "voice": [
        ".........####.........",
        "........#oooo#....#...",
        "........#oooo#..#..#..",
        "........#oooo#...#.#..",
        ".....#..#oooo#..#..#..",
        ".....#...####.....#...",
        "......#......#........",
        ".......######.........",
        "..........##..........",
        "........######........",
        "......................",
    ],
    "quiet": [
        "......########........",
        "......#oooooo#..###...",
        "......#oooooo#...#....",
        "......#oo##oo#..###...",
        "......#oo##oo#........",
        "......#oooooo#.##.....",
        "......#oooooo#..#.....",
        "......#oooooo#.##.....",
        "......########........",
        "......###..###........",
        "......########........",
    ],
    "multi": [
        ".........o..o.........",
        "..######..oo..######..",
        "..#oooo#......#oooo#..",
        "..#oooo#.o..o.#oooo#..",
        "..#oooo#..oo..#oooo#..",
        "..#oooo#......#oooo#..",
        "..#oooo#......#oooo#..",
        "..#oooo#......#oooo#..",
        "..######......######..",
        "..##..##......##..##..",
        "..######......######..",
    ],
}


def pixel(key, accent="#FF6B2C"):
    rows = PIX[key]
    u = 4
    w, h = len(rows[0]) * u, len(rows) * u
    out = []
    for y, r in enumerate(rows):
        for x, c in enumerate(r):
            if c != ".":
                out.append(f'<rect x="{x * u}" y="{y * u}" width="{u}" height="{u}" fill="{INK if c == "#" else accent}"/>')
    return f'<svg viewBox="-4 -14 {w + 8} {h + 28}" width="100%" xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges">{"".join(out)}</svg>'


STYLES = [("line", "Čierna linka"), ("blob", "Linka a farebná škvrna"), ("sticker", "Nálepka"), ("geo", "Farebné plochy"),
          ("mono", "Jednofarebná pečiatka"), ("riso", "Dvojfarebná tlač"), ("pixel", "Pixely")]


def draw(key, style, accent="#FF6B2C", seed=0):
    return pixel(key, accent) if style == "pixel" else render(key, style, accent, seed=seed)


if __name__ == "__main__":
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    h = '<meta charset="utf-8"><body style="background:#E8EAEE;font:12px -apple-system"><table cellspacing="8">'
    for s, name in STYLES:
        h += f"<tr><td>{name}</td>" + "".join(
            f'<td style="background:#fff;border-radius:14px;padding:8px;width:150px">{draw(k, s, seed=i)}</td>' for i, k in enumerate(SCENES)) + "</tr>"
    open(os.path.join(here, "draw.html"), "w").write(h + "</table></body>")
