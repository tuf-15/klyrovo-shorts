from manim import *
import json, math, os

config.pixel_width, config.pixel_height, config.frame_rate = 1080, 1920, 30
config.frame_width, config.frame_height = 9, 16
config.background_color = "#0B0F14"

ROOT = os.path.dirname(os.path.abspath(__file__))
DUR = json.load(open(f"{ROOT}/dur.json"))
GREEN, RED, YEL, WHITE, GREY = "#39FF88", "#FF4D5E", "#FFD60A", "#F2F5F7", "#7A8794"
PANEL = "#121922"
MONO, FONT = "DejaVu Sans Mono", "Inter"

T0, T_END = 1e-6, 50 * 3.156e7          # race clock: 1 microsecond -> 50 years
LT0, LTE = math.log10(T0), math.log10(T_END)
RACE_START, RACE_LEN = 3.8, 10.0
LANES = [  # letter, password, seconds to crack, colour
    ("A", "P@ssw0rd!", 2e-4, "#4CC9F0"),
    ("B", "Summer2024!", 0.064, "#F72585"),
    ("C", "Xk9#mQ2v", 609569.0, "#FFB020"),
    ("D", "lamp-otter-violin-\ntaco-cloud", 2.843e9, "#39FF88"),
]
BAR_L, BAR_R = -2.65, 3.6


def human(t):
    if t < 1:
        return f"{t:.6f} sec" if t < 1e-3 else f"{t:.3f} sec"
    for unit, s in (("years", 3.156e7), ("days", 86400), ("hours", 3600), ("min", 60)):
        if t >= s:
            v = t / s
            return f"{v:.0f} {unit}" if v >= 10 else f"{v:.1f} {unit}"
    return f"{t:.0f} sec"


def u_of(T):
    return (math.log10(T) - LT0) / (LTE - LT0)


class Race(Scene):
    def construct(self):
        self.marks = []
        say = lambda k, t: self.marks.append({"type": "voice", "key": k, "t": t})
        sfx = lambda kind, **kw: self.marks.append({"type": "sfx", "kind": kind, "t": self.renderer.time, **kw})

        title = VGroup(Text("WHICH PASSWORD", font=FONT, weight=BOLD, font_size=64, color=WHITE),
                       Text("SURVIVES?", font=FONT, weight=BOLD, font_size=88, color=YEL)).arrange(DOWN, buff=0.1)
        title.move_to(UP * 6.0)

        u = ValueTracker(0.0)
        cracked = [False] * 4
        lanes = VGroup()
        bars = []
        for i, (L, pw, T, col) in enumerate(LANES):
            y = 2.35 - i * 1.75
            badge = VGroup(Circle(radius=0.5, color=col, fill_color=col, fill_opacity=1),
                           Text(L, font=FONT, weight=BOLD, font_size=54, color="#0B0F14"))
            badge.move_to([-3.4, y, 0])
            ptxt = Text(pw, font=MONO, weight=BOLD, font_size=50 if "\n" not in pw else 36, color=WHITE, line_spacing=0.8)
            ptxt.move_to([0, y + 0.32, 0]).align_to([BAR_L, 0, 0], LEFT)
            track = Rectangle(width=BAR_R - BAR_L, height=0.34, stroke_width=0, fill_color="#1A222C",
                              fill_opacity=1).move_to([(BAR_L + BAR_R) / 2, y - 0.42, 0])
            lanes.add(VGroup(badge, ptxt, track))
            bars.append((T, col, y))
        def mk_bar(i):
            T, col, y = bars[i]
            def f():
                p = min(1.0, max(0.002, (math.log10(10 ** (LT0 + u.get_value() * (LTE - LT0))) - LT0)
                                 / (math.log10(T) - LT0)))
                c = RED if cracked[i] else col
                return Rectangle(width=(BAR_R - BAR_L) * p, height=0.34, stroke_width=0, fill_color=c,
                                 fill_opacity=1).move_to([BAR_L, y - 0.42, 0], aligned_edge=LEFT)
            return always_redraw(f)
        bar_objs = [mk_bar(i) for i in range(4)]

        lab = Text("HACKING TIME", font=FONT, weight=BOLD, font_size=30, color=GREY).move_to(UP * 4.55)
        clock = always_redraw(lambda: Text(human(10 ** (LT0 + u.get_value() * (LTE - LT0))), font=MONO,
                                           weight=BOLD, font_size=72, color=YEL).move_to(UP * 3.85))
        note = Text("attacker: 10 billion guesses / second", font=FONT, font_size=26, color=GREY).move_to(DOWN * 4.15)

        # faint moving grid so the background is never dead
        grid = VGroup(*[Line([-5, y, 0], [5, y, 0], stroke_width=1.5, color="#1C2A36") for y in range(-9, 10)],
                      *[Line([x, -9, 0], [x, 9, 0], stroke_width=1.5, color="#1C2A36") for x in range(-5, 6)])
        grid.add_updater(lambda m, dt: m.shift(DOWN * dt * 0.35) if m.get_center()[1] > -1 else m.shift(UP))
        self.add(grid)
        # ---- 0s: everything on screen from the first frame (hook)
        self.add(title, lanes, *bar_objs, note)
        say("l1", 0.15)
        self.wait(2.75)
        cta = VGroup(RoundedRectangle(width=7.6, height=0.95, corner_radius=0.3, fill_color=WHITE, fill_opacity=1,
                                      stroke_width=0),
                     Text("Comment A, B, C or D", font=FONT, weight=BOLD, font_size=40, color="#0B0F14"))
        cta[1].move_to(cta[0]); cta.move_to(DOWN * 4.15)
        say("l2", 2.85); sfx("pop")
        self.play(FadeOut(note, run_time=0.1), FadeIn(cta, scale=1.2), run_time=0.25)
        self.wait(RACE_START - 0.5 - self.renderer.time)
        go = Text("GO!", font=FONT, weight=BOLD, font_size=140, color=YEL).move_to(UP * 3.9)
        sfx("alert")
        self.play(FadeIn(go, scale=2), run_time=0.2)
        self.play(FadeOut(go, scale=0.5), FadeIn(lab), run_time=0.3)
        self.add(clock)

        # ---- race: clock never stops; cracks happen on the way
        flash = Rectangle(width=9.2, height=16.2, fill_color=RED, fill_opacity=0, stroke_width=0)
        self.add(flash)
        sfx("ticks", dur=RACE_LEN * 0.8)
        events = [(u_of(T), i) for i, (_, _, T, _) in enumerate(LANES) if T < T_END]
        cur = 0.0
        for ue, i in sorted(events):
            self.play(u.animate.set_value(ue), run_time=RACE_LEN * (ue - cur), rate_func=linear)
            cur = ue
            cracked[i] = True
            y = bars[i][2]
            stamp = Text("CRACKED", font=FONT, weight=BOLD, font_size=58, color=RED).rotate(-0.18)
            stamp.add_background_rectangle(color="#0B0F14", opacity=0.75, buff=0.08)
            stamp.move_to([0.6, y, 0])
            lanes[i][1].set_color(GREY)
            sfx("buzz")
            say({0: "l3", 1: "l4", 2: "l5"}[i], self.renderer.time + 0.05)
            # keep the clock moving while the stamp lands
            nxt = min([e for e, _ in events if e > ue] + [1.0])
            step = min(0.3, RACE_LEN * (nxt - ue) * 0.9)
            flash.set_fill(opacity=0.22)
            self.play(u.animate.set_value(ue + step / RACE_LEN), FadeIn(stamp, scale=1.8),
                      flash.animate.set_fill(opacity=0), run_time=step, rate_func=linear)
            cur = ue + step / RACE_LEN
        self.play(u.animate.set_value(1.0), run_time=RACE_LEN * (1.0 - cur), rate_func=linear)

        # ---- D survives
        y = bars[3][2]
        self.play(FadeOut(cta), run_time=0.15)
        surv = Text("STILL HACKING…", font=FONT, weight=BOLD, font_size=44, color=GREEN).move_to([0.6, y, 0])
        surv.add_background_rectangle(color="#0B0F14", opacity=0.75, buff=0.08)
        glow = SurroundingRectangle(lanes[3], color=GREEN, buff=0.18, corner_radius=0.15, stroke_width=6)
        sfx("ding")
        say("l6", self.renderer.time + 0.15)
        self.play(FadeIn(surv, scale=1.4), Create(glow), run_time=0.35)
        need = Text("needs ~90 years", font=MONO, weight=BOLD, font_size=44, color=GREEN).next_to(glow, DOWN, buff=0.35)
        self.play(FadeIn(need), run_time=0.25)
        self.wait(max(0.0, 14.0 + DUR["l6"] + 0.25 - self.renderer.time))

        punch = VGroup(Text("LENGTH", font=FONT, weight=BOLD, font_size=96, color=GREEN),
                       Text(">", font=FONT, weight=BOLD, font_size=96, color=WHITE),
                       Text("SYMBOLS", font=FONT, weight=BOLD, font_size=96, color=RED)).arrange(RIGHT, buff=0.3)
        punch.scale_to_fit_width(8.0).move_to(UP * 4.0)
        sfx("ding")
        say("l7", self.renderer.time + 0.1)
        self.play(FadeOut(clock), FadeOut(lab), FadeIn(punch, scale=1.3), run_time=0.3)
        self.wait(DUR["l7"] + 0.9)
        json.dump(self.marks, open(f"{ROOT}/marks.json", "w"))
