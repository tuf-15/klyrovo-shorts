"""'Which password is stronger?' — 4 fast rounds, A vs B, answer every ~2.7 s."""
from manim import *
import json, os

config.pixel_width, config.pixel_height, config.frame_rate = 1080, 1920, 30
config.frame_width, config.frame_height = 9, 16
config.background_color = "#0B0F14"

ROOT = os.path.dirname(os.path.abspath(__file__))
DUR = json.load(open(f"{ROOT}/dur.json"))
GREEN, RED, YEL, WHITE, GREY, BLUE = "#39FF88", "#FF4D5E", "#FFD60A", "#F2F5F7", "#7A8794", "#4CC9F0"
PANEL = "#121922"
MONO, FONT = "DejaVu Sans Mono", "Inter"

# (A, B, time A, time B, winner: "A" | "B" | None for trick)
ROUNDS = [
    ("Dragon2023!", "xqzvbmtk", "instantly", "21 seconds", "B"),
    ("k9#Lp2", "12345678901234567890", "1 minute", "instantly", "A"),
    ("Xk9#mQ2v", "lamp-otter-violin-taco-cloud", "7 days", "90 years", "B"),
    ("iloveyou123", "Iloveyou123!", "instantly", "instantly", None),
]
CARD_W, CARD_H = 7.6, 2.35


def card(label, pw, col):
    box = RoundedRectangle(width=CARD_W, height=CARD_H, corner_radius=0.3, stroke_color=GREY, stroke_width=5,
                           fill_color=PANEL, fill_opacity=1)
    tag = VGroup(Circle(radius=0.38, color=col, fill_color=col, fill_opacity=1),
                 Text(label, font=FONT, weight=BOLD, font_size=44, color="#0B0F14"))
    tag.move_to(box.get_corner(UL) + RIGHT * 0.65 + DOWN * 0.6)
    t = Text(pw, font=MONO, weight=BOLD, font_size=60, color=WHITE)
    if t.width > CARD_W - 0.8:
        t.scale_to_fit_width(CARD_W - 0.8)
    t.move_to(box).shift(DOWN * 0.1)
    return VGroup(box, tag, t)


class Rounds(Scene):
    def construct(self):
        marks = []
        say = lambda k: marks.append({"type": "voice", "key": k, "t": self.renderer.time + 0.05})
        sfx = lambda kind, **kw: marks.append({"type": "sfx", "kind": kind, "t": self.renderer.time, **kw})

        grid = VGroup(*[Line([-5, y, 0], [5, y, 0], stroke_width=1.5, color="#1C2A36") for y in range(-9, 10)],
                      *[Line([x, -9, 0], [x, 9, 0], stroke_width=1.5, color="#1C2A36") for x in range(-5, 6)])
        grid.add_updater(lambda m, dt: m.shift(DOWN * dt * 0.35) if m.get_center()[1] > -1 else m.shift(UP))
        title = VGroup(Text("WHICH PASSWORD", font=FONT, weight=BOLD, font_size=64, color=WHITE),
                       Text("IS STRONGER?", font=FONT, weight=BOLD, font_size=84, color=YEL)).arrange(DOWN, buff=0.1)
        title.move_to(UP * 6.05)
        note = Text("attacker: 10 billion guesses / sec", font=FONT, font_size=26, color=GREY).move_to(DOWN * 4.6)
        self.add(grid, title, note)

        prev = None
        for r, (pa, pb, ta, tb, win) in enumerate(ROUNDS):
            rl = Text(f"ROUND {r + 1}/4", font=FONT, weight=BOLD, font_size=40, color=GREY).move_to(UP * 4.35)
            A = card("A", pa, BLUE).move_to(UP * 2.2)
            B = card("B", pb, "#F72585").move_to(DOWN * 1.6)
            vs = Text("VS", font=FONT, weight=BOLD, font_size=56, color=YEL).move_to(UP * 0.3)
            bar_bg = Rectangle(width=6, height=0.16, stroke_width=0, fill_color="#1C2A36", fill_opacity=1)
            bar_bg.move_to(DOWN * 3.45)
            bar = Rectangle(width=6, height=0.16, stroke_width=0, fill_color=YEL, fill_opacity=1).move_to(bar_bg)
            grp = VGroup(rl, A, vs, B, bar_bg, bar)
            if r == 0:
                self.add(grp)           # first frame already shows round 1 — no intro
                say("h")
            else:
                sfx("pop")
                self.play(FadeOut(prev, shift=LEFT * 2), FadeIn(grp, shift=LEFT * 2), run_time=0.3)
            # think time: shrinking bar + ticks
            think = 2.6 if r == 0 else 1.35
            sfx("ticks", dur=think)
            self.play(bar.animate.stretch_to_fit_width(0.01).align_to(bar_bg, LEFT), run_time=think,
                      rate_func=linear)
            # reveal
            anims = []
            for c, t, ok in ((A, ta, win == "A"), (B, tb, win == "B")):
                col = GREEN if ok else RED
                msg = f"lasts {t}" if ok else ("cracked instantly" if t == "instantly" else f"cracked in {t}")
                tl = Text(msg, font=MONO, weight=BOLD, font_size=36, color=col)
                tl.move_to(c[0].get_bottom() + UP * 0.38)
                anims += [c[0].animate.set_stroke(col, width=9), FadeIn(tl, shift=UP * 0.15)]
                if not ok:
                    anims.append(c[2].animate.set_opacity(0.35))
                grp.add(tl)
            if win is None:
                sfx("buzz")
                trick = Text("TRICK QUESTION!", font=FONT, weight=BOLD, font_size=64, color=RED)
                trick.scale_to_fit_width(7.4).move_to(UP * 0.3)
                trick.add_background_rectangle(color="#0B0F14", opacity=0.9, buff=0.12)
                anims += [FadeOut(vs), FadeIn(trick, scale=1.5)]
                grp.add(trick)
                say("t")
            else:
                sfx("ding")
                star = Text("STRONGER", font=FONT, weight=BOLD, font_size=36, color="#0B0F14")
                badge = VGroup(RoundedRectangle(width=star.width + 0.5, height=0.62, corner_radius=0.3,
                                                fill_color=GREEN, fill_opacity=1, stroke_width=0), star)
                star.move_to(badge[0])
                w = A if win == "A" else B
                badge.move_to(w[0].get_corner(UR) + LEFT * (badge.width / 2 + 0.25) + DOWN * 0.55)
                anims.append(FadeIn(badge, scale=1.6))
                grp.add(badge)
            self.play(*anims, run_time=0.3)
            self.wait(0.75 if win else DUR["t"] + 0.2)
            prev = grp

        # end: score prompt
        end = VGroup(Text("YOUR SCORE?", font=FONT, weight=BOLD, font_size=96, color=YEL),
                     Text("_ / 4", font=MONO, weight=BOLD, font_size=120, color=WHITE),
                     Text("comment it below", font=FONT, weight=BOLD, font_size=48, color=GREEN)).arrange(DOWN, buff=0.5)
        for m in end:
            if m.width > 7.8:
                m.scale_to_fit_width(7.8)
        end.move_to(DOWN * 0.2)
        sfx("ding"); say("e")
        self.play(FadeOut(prev), FadeIn(end, scale=1.2), run_time=0.3)
        self.wait(DUR["e"] + 0.8)
        json.dump(marks, open(f"{ROOT}/marks.json", "w"))
