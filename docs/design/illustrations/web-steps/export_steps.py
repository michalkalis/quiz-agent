"""Website "How a quiz goes" step illustrations (#254, task 254.5). Same recipe as start-setup: the scenes are
added to draw2.S and exported with start-setup/export_final.build, so the print look is identical.

Usage: python3 export_steps.py <out_dir>
Writes step<N>-<name>.svg (light), -dark.svg (dark backgrounds) and -card.svg (on the step's coloured card)."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "start-setup"))
OUT = sys.argv[1]
# export_final writes its own seven scenes on import; point that at a throwaway folder so start-setup stays untouched.
sys.argv = [sys.argv[0], tempfile.mkdtemp()]
import draw2  # noqa: E402
from export_final import DARK_COLOUR, build  # noqa: E402

S = draw2.S
# 1 Trubbo reads the question aloud: a phone with sound waves, the question bubble coming out of it.
S["step_read"] = [
    ("rect", "H", {"x": 8, "y": 30, "width": 20, "height": 34, "rx": 5, "transform": "rotate(-10 18 47)"}),
    ("path", "A", {"d": "M48 6 H80 Q90 6 90 16 V34 Q90 44 80 44 H50 L36 52 L40 42 Q36 39 36 34 V16 Q36 6 48 6 Z"}),
    ("path", "L", {"d": "M56 19 Q56 13 63 13 Q70 13 70 19 Q70 24 63 26 V30"}),
    ("circle", "C", {"cx": 63, "cy": 36.5, "r": 2.4}),
    ("path", "L", {"d": "M7.4 24.5 A8 8 0 0 1 17.5 19.4 M1.7 22.7 A14 14 0 0 1 19.3 13.7"}),
]
# 2 You answer out loud: a person, voice waves from the mouth.
S["step_answer"] = [
    ("path", "A", {"d": "M8 66 Q8 42 30 42 Q52 42 52 66 Z"}),
    ("circle", "H", {"cx": 30, "cy": 24, "r": 12}),
    ("path", "L", {"d": "M52 20 Q57 26 52 32 M61 13 Q69 26 61 39 M70 6 Q81 26 70 46"}),
]
# 3 Meaning counts, not exact wording: two differently worded answers, both ticked.
S["step_meaning"] = [
    ("path", "A", {"d": "M14 6 H40 Q48 6 48 14 V24 Q48 32 40 32 H18 L8 38 L10 29 Q6 27 6 22 V14 Q6 6 14 6 Z"}),
    ("path", "A", {"d": "M56 30 H80 Q88 30 88 38 V46 Q88 51 84 53 L86 62 L76 56 H56 Q48 56 48 48 V38 Q48 30 56 30 Z"}),
    ("path", "L", {"d": "M14 15 H40 M14 23 H28"}),
    ("path", "L", {"d": "M56 39 H66 M71 39 H80 M56 47 H74"}),
    ("path", "L", {"d": "M17 52 L23 58 L35 45"}),
    ("path", "L", {"d": "M60 12 L66 18 L78 5"}),
]
# 4 A short explanation after every answer: a light bulb, the "now I get it" moment.
S["step_explain"] = [
    ("path", "A", {"d": "M48 6 Q67 6 67 25 Q67 35 59 42 V48 H37 V42 Q29 35 29 25 Q29 6 48 6 Z"}),
    ("rect", "H", {"x": 38, "y": 51, "width": 20, "height": 7, "rx": 3.5}),
    ("rect", "H", {"x": 42, "y": 60, "width": 12, "height": 5, "rx": 2.5}),
    ("path", "L", {"d": "M37 25 Q37 15 46 14"}),
    ("path", "L", {"d": "M17 10 L22 15 M10 27 H17 M79 10 L74 15 M86 27 H79"}),
]

# name, scene, accent on a white/soft card (layout B), (accent, dark?) on the step's coloured card (layout A)
STEPS = [
    ("step1-read", "step_read", "#2C45F5", ("#FF6B2C", True)),  # blue card: pale ink
    ("step2-answer", "step_answer", "#E0A800", ("#2C45F5", False)),  # yellow card
    ("step3-meaning", "step_meaning", "#16B386", ("#E8317F", False)),  # green card
    ("step4-explain", "step_explain", "#7A5CFF", ("#FFD23F", True)),  # purple card: pale ink
]
DARK = {"#2C45F5": DARK_COLOUR["relaxed"]}  # the app blue sinks into dark backgrounds, as in start-setup

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for i, (name, scene, colour, (card_colour, card_dark)) in enumerate(STEPS, 1):
        files = {
            f"{name}.svg": build(scene, colour, f"w{i}"),
            f"{name}-dark.svg": build(scene, DARK.get(colour, colour), f"w{i}d", dark=True),
            f"{name}-card.svg": build(scene, card_colour, f"w{i}c", dark=card_dark),
        }
        for fn, svg in files.items():
            with open(os.path.join(OUT, fn), "w") as f:
                f.write(svg)
