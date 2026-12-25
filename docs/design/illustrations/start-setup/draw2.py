"""Round 2: line + print combinations, new scenes."""
import draw
from draw import INK, attrs

S = draw.SCENES
S["one_people"] = [
    ("path", "A", {"d": "M6 62 Q6 42 21 42 Q36 42 36 62 Z"}), ("circle", "H", {"cx": 21, "cy": 29, "r": 8}),
    ("path", "A", {"d": "M60 62 Q60 42 75 42 Q90 42 90 62 Z"}), ("circle", "H", {"cx": 75, "cy": 29, "r": 8}),
    ("path", "A", {"d": "M28 64 Q28 38 48 38 Q68 38 68 64 Z"}), ("circle", "H", {"cx": 48, "cy": 22, "r": 10}),
    ("rect", "B", {"x": 41, "y": 44, "width": 14, "height": 22, "rx": 3}), ("circle", "C", {"cx": 48, "cy": 55, "r": 2.2}),
]
S["one_sofa"] = [
    ("circle", "H", {"cx": 37, "cy": 17, "r": 8}), ("circle", "H", {"cx": 59, "cy": 17, "r": 8}),
    ("path", "A", {"d": "M16 48 V32 Q16 26 22 26 H74 Q80 26 80 32 V48 Z"}),
    ("path", "B", {"d": "M8 40 Q8 36 12 36 Q18 36 18 42 V46 H78 V42 Q78 36 84 36 Q88 36 88 40 V58 H8 Z"}),
    ("path", "L", {"d": "M16 58 V65 M80 58 V65"}),
]
S["kids"] = [
    ("path", "A", {"d": "M8 64 Q8 40 27 40 Q46 40 46 64 Z"}), ("circle", "H", {"cx": 27, "cy": 23, "r": 11}),
    ("path", "A", {"d": "M48 64 Q48 50 59 50 Q70 50 70 64 Z"}), ("circle", "H", {"cx": 59, "cy": 39, "r": 7.5}),
    ("circle", "C", {"cx": 51.5, "cy": 33, "r": 2.5}), ("circle", "C", {"cx": 66.5, "cy": 33, "r": 2.5}),
    ("path", "A", {"d": "M72 64 Q72 54 81 54 Q90 54 90 64 Z"}), ("circle", "H", {"cx": 81, "cy": 45, "r": 6}),
]
S["calm_drink"] = [
    ("path", "L", {"d": "M56 4 L47 40"}),
    ("path", "A", {"d": "M32 18 H64 L60 64 H36 Z"}),
    ("path", "B", {"d": "M34 32 H62 L59.500 62 H36.500 Z".replace(".500", ".5")}),
    ("circle", "H", {"cx": 68, "cy": 18, "r": 8}),
    ("circle", "C", {"cx": 44, "cy": 44, "r": 2}), ("circle", "C", {"cx": 52, "cy": 52, "r": 2}),
]
S["quiet"] = [
    ("rect", "A", {"x": 20, "y": 6, "width": 38, "height": 60, "rx": 8}),
    ("rect", "B", {"x": 25, "y": 13, "width": 28, "height": 40, "rx": 3}),
    ("circle", "C", {"cx": 39, "cy": 33, "r": 4}),
    ("path", "L", {"d": "M32 33 a7 7 0 0 1 14 0"}),
    ("rect", "H", {"x": 73, "y": 8, "width": 10, "height": 17, "rx": 5}),
    ("path", "L", {"d": "M68 20 Q68 31 78 31 Q88 31 88 20 M78 31 V37"}),
    ("path", "L", {"d": "M66 38 L91 6"}),
]


def second_for(accent):
    return "#E8317F" if accent.upper() in ("#2C45F5", "#7A5CFF") else "#2C45F5"


def render(key, style, accent):
    second = second_for(accent)
    uid = f"{key}{style}"
    defs, under, over = "", [], []
    if style == "halftone":
        defs = f'<pattern id="p{uid}" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(30)"><circle cx="2.5" cy="2.5" r="1.5" fill="{accent}"/></pattern>'
    if style == "hatch":
        defs = f'<pattern id="p{uid}" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(40)"><rect width="2.2" height="5" fill="{accent}"/></pattern>'
    for kind, role, a in S[key]:
        a2 = dict(a)
        a2["transform"] = (a.get("transform", "") + " translate(4 3)").strip()
        if style in ("offset", "duoline") and role == "A":
            under.append(f'<{kind} {attrs(a2)} fill="{accent}"/>')
        if style in ("halftone", "hatch") and role == "A":
            under.append(f'<{kind} {attrs(a2)} fill="url(#p{uid})"/>')
        if style == "risoline":
            if role == "A":
                under.append(f'<{kind} {attrs(a)} fill="{accent}" fill-opacity=".9" style="mix-blend-mode:multiply"/>')
            elif role in ("B", "H", "W"):
                a3 = dict(a)
                a3["transform"] = (a.get("transform", "") + " translate(3 2)").strip()
                under.append(f'<{kind} {attrs(a3)} fill="{second}" fill-opacity=".85" style="mix-blend-mode:multiply"/>')
        line = second if style == "duoline" else INK
        sw = 2.6
        if style == "risoline":
            if role == "L":
                over.append(f'<{kind} {attrs(a)} fill="none" stroke="{INK}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>')
            elif role == "C":
                over.append(f'<{kind} {attrs(a)} fill="{INK}"/>')
            continue
        if role == "L":
            st = f'fill="none" stroke="{line}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"'
        elif role == "C":
            st = f'fill="{line}"'
        elif role == "W":
            st = f'fill="#fff" stroke="{line}" stroke-width="{sw}"'
        else:
            st = f'fill="none" stroke="{line}" stroke-width="{sw}" stroke-linejoin="round"'
        over.append(f"<{kind} {attrs(a)} {st}/>")
    return (f'<svg viewBox="0 0 96 72" width="100%" xmlns="http://www.w3.org/2000/svg" style="isolation:isolate"><defs>{defs}</defs>'
            f'{"".join(under)}{"".join(over)}</svg>')


NEW = ["offset", "risoline", "duoline", "halftone", "hatch"]


def draw2(key, style, accent):
    if style in NEW:
        return render(key, style, accent)
    return draw.render(key, style, accent, second=second_for(accent))


if __name__ == "__main__":
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    cols = {"one": "#FF6B2C", "one_people": "#FF6B2C", "one_sofa": "#FF6B2C", "kids": "#E0A800", "multi": "#7A5CFF", "fast": "#E8317F",
            "calm": "#2C45F5", "calm_drink": "#2C45F5", "voice": "#16B386", "quiet": "#6B7280"}
    h = '<meta charset="utf-8"><body style="background:#E8EAEE;font:12px -apple-system"><table cellspacing="6">'
    for s in NEW + ["line", "riso"]:
        h += f"<tr><td>{s}</td>" + "".join(f'<td style="background:#fff;border-radius:12px;padding:6px;width:112px">{draw2(k, s, c)}</td>' for k, c in cols.items()) + "</tr>"
    open(os.path.join(here, "draw2.html"), "w").write(h + "</table></body>")
