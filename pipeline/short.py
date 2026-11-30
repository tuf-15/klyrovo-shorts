from manim import *
import math, json, os
from lines import TEXT

LANG = os.environ.get("SHORT_LANG", "ru")
L = TEXT[LANG]
DUR = json.load(open(f"/home/claude/short/audio/{LANG}/durations.json"))
PAD = 0.12

config.pixel_width = 1080
config.pixel_height = 1920
config.frame_rate = 30
config.frame_width = 9
config.frame_height = 16
config.background_color = "#0B0F14"

FONT = "Inter"
MONO = "DejaVu Sans Mono"
GREEN_ = "#39FF88"
RED_ = "#FF4D5E"
ORANGE_ = "#FFB020"
WHITE_ = "#F2F5F7"
GREY_ = "#7A8794"
PANEL = "#121922"

LEFT_X = -3.7
RIGHT_X = 3.5   # keep clear of the Shorts button column
MAXW = RIGHT_X - LEFT_X
CENTER_Y = 1.0  # content sits above the Shorts caption area


def fit(m, w=MAXW):
    if m.width > w:
        m.scale_to_fit_width(w)
    return m


def T(s, size=40, color=WHITE_, weight=NORMAL, font=FONT, **kw):
    return fit(Text(s, font=font, font_size=size, color=color, weight=weight, **kw))


def panel(w, h, stroke=GREY_):
    return RoundedRectangle(width=w, height=h, corner_radius=0.22,
                            stroke_color=stroke, stroke_width=4,
                            fill_color=PANEL, fill_opacity=1)


def left(m):
    return m.align_to([LEFT_X, 0, 0], LEFT)


class Beat(Scene):
    """Scene whose pacing follows the narration; logs voice + sfx cue times."""

    def construct(self):
        self.marks = []
        self.build()
        os.makedirs(f"/home/claude/short/timing/{LANG}", exist_ok=True)
        json.dump(self.marks, open(f"/home/claude/short/timing/{LANG}/{type(self).__name__}.json", "w"))

    def now(self):
        return self.renderer.time

    def vstart(self, key):
        self._vs = (key, self.now())
        self.marks.append({"type": "voice", "key": key, "t": self.now()})

    def vend(self):
        key, t0 = self._vs
        rest = t0 + DUR[key] + PAD - self.now()
        if rest > 0.02:
            self.wait(rest)

    def sfx(self, kind, **kw):
        self.marks.append({"type": "sfx", "kind": kind, "t": self.now(), **kw})


class S1Hook(Beat):
    def build(self):
        title = T(L["s1_title"], 66, weight=BOLD, line_spacing=0.9, t2c={L["s1_red"]: RED_})
        box = panel(6.4, 1.4)
        lab = T(L["s1_lab"], 30, GREY_)
        dots = T("••••••••", 80, GREEN_, font=MONO)
        q = T(L["s1_q"], 40, GREY_)
        boxg = VGroup(lab, box).arrange(DOWN, buff=0.15)
        lab.align_to(box, LEFT)
        VGroup(title, boxg, q).arrange(DOWN, buff=0.8).move_to(UP * CENTER_Y)
        dots.move_to(box)

        self.vstart("S1_0")
        self.play(Write(title), run_time=1.3)
        self.play(FadeIn(boxg), run_time=0.3)
        self.sfx("type", n=8, dur=0.8)
        self.play(AddTextLetterByLetter(dots), run_time=0.8)
        self.vend()
        self.vstart("S1_1")
        self.play(FadeIn(q, shift=UP * 0.2), run_time=0.4)
        self.vend()


class S2Brute(Beat):
    def build(self):
        head = T(L["s2_head"], 96, GREEN_, weight=BOLD, font=MONO)
        sub = T(L["s2_sub"], 34, GREY_, font=MONO)
        expl = T(L["s2_expl"], 46, line_spacing=0.9, t2c={L["s2_hl"]: GREEN_})
        box = panel(5.4, 2.1)
        fmt = lambda n: L["s2_cnt"].format(n=f"{n:,}".replace(",", L["s2_sep"]))
        cnt0 = T(fmt(4822), 34, GREY_, font=MONO)
        ok = T(L["s2_ok"], 60, GREEN_, weight=BOLD)
        note = T(L["s2_note"], 36, line_spacing=0.9)
        top = VGroup(head, sub).arrange(DOWN, buff=0.22)
        VGroup(top, expl, box, cnt0, ok, note).arrange(DOWN, buff=0.45).move_to(UP * CENTER_Y)
        cnt_pos = cnt0.get_center()

        tr = ValueTracker(0)
        code = always_redraw(lambda: T(f"{int(tr.get_value()):04d}", 130, WHITE_, font=MONO).move_to(box))
        cnt = always_redraw(lambda: T(fmt(int(tr.get_value()) + 1), 34, GREY_, font=MONO).move_to(cnt_pos))

        self.vstart("S2_0")
        self.play(FadeIn(top, shift=DOWN * 0.2), run_time=0.4)
        self.play(Write(expl), run_time=1.0)
        self.vend()
        self.vstart("S2_1")
        self.play(FadeIn(box), run_time=0.25)
        self.add(code, cnt)
        run = max(1.6, DUR["S2_1"] - 0.9)
        self.sfx("ticks", dur=run)
        self.play(tr.animate.set_value(4821), run_time=run, rate_func=linear)
        code.clear_updaters()
        cnt.clear_updaters()
        found = T("4821", 130, GREEN_, font=MONO).move_to(box)
        self.sfx("ding")
        self.play(Transform(code, found), box.animate.set_stroke(GREEN_), run_time=0.25)
        self.play(FadeIn(ok, scale=1.4), run_time=0.25)
        self.vend()
        self.vstart("S2_2")
        self.play(FadeIn(note, shift=UP * 0.2), run_time=0.4)
        self.vend()
        self.wait(0.2)


class S3Growth(Beat):
    def build(self):
        head = T(L["s3_head"], 58, weight=BOLD, line_spacing=0.9)
        note = T(L["s3_note"], 26, GREY_)
        secs = [0.01, 21, 21834, 3.226e11, 4.36e12]
        cols = [RED_, RED_, ORANGE_, GREEN_, GREEN_]
        lo, hi = -3.0, math.log10(4.36e12)
        built = []
        for (label, tlabel), s, col in zip(L["s3_rows"], secs, cols):
            lab = T(label, 28, WHITE_, font=MONO)
            tl = T(tlabel, 32, col, weight=BOLD)
            track = Rectangle(width=MAXW, height=0.36, stroke_width=0, fill_color="#1A222C", fill_opacity=1)
            length = max(0.22, (math.log10(s) - lo) / (hi - lo) * MAXW)
            bar = Rectangle(width=length, height=0.36, stroke_width=0, fill_color=col, fill_opacity=1)
            line = VGroup(lab, tl)
            g = VGroup(line, track).arrange(DOWN, buff=0.16)
            left(track)
            left(lab.set_y(line.get_y()))
            tl.set_y(line.get_y()).align_to([RIGHT_X, 0, 0], RIGHT)
            bar.move_to(track).align_to(track, LEFT)
            g.add(bar)
            built.append((g, lab, tl, track, bar))
        table = VGroup(*[b[0] for b in built]).arrange(DOWN, buff=0.5)
        punch = T(L["s3_punch"], 46, GREEN_, weight=BOLD)
        hdr = VGroup(head, note).arrange(DOWN, buff=0.25)
        VGroup(hdr, table, punch).arrange(DOWN, buff=0.6).move_to(UP * CENTER_Y)
        for g, lab, tl, track, bar in built:
            g.shift(RIGHT * (LEFT_X - track.get_left()[0]))

        self.vstart("S3_0")
        self.play(FadeIn(head, shift=DOWN * 0.2), run_time=0.5)
        self.play(FadeIn(note), run_time=0.3)
        self.vend()
        for i, (g, lab, tl, track, bar) in enumerate(built):
            self.vstart(f"S3_r{i}")
            self.play(FadeIn(lab), FadeIn(track), run_time=0.25)
            self.sfx("rise", dur=0.6, pitch=i)
            self.play(GrowFromEdge(bar, LEFT), run_time=0.6)
            self.sfx("pop")
            self.play(FadeIn(tl, shift=LEFT * 0.2), run_time=0.25)
            self.vend()
        best = SurroundingRectangle(built[-1][0], color=GREEN_, buff=0.15, corner_radius=0.12)
        self.vstart("S3_p")
        self.sfx("ding")
        self.play(Create(best), FadeIn(punch, shift=UP * 0.2), run_time=0.6)
        self.vend()
        self.wait(0.4)


class S4Dict(Beat):
    def build(self):
        head = T(L["s4_head"], 70, RED_, weight=BOLD)
        box = panel(6.8, 1.3)
        pw = T("qwerty123456", 60, WHITE_, font=MONO)
        q = T(L["s4_q"], 40)
        res = T(L["s4_res"], 54, RED_, weight=BOLD)
        leaked = ["123456", "password", "123456789", "qwerty123",
                  "iloveyou", "qwerty123456", "11111111", "admin"]
        lst = VGroup(*[T(p, 34, RED_ if p == "qwerty123456" else GREY_, font=MONO)
                       for p in leaked]).arrange(DOWN, buff=0.12, aligned_edge=LEFT)
        lp = panel(5.0, lst.height + 0.5)
        cap = T(L["s4_cap"], 28, GREY_)
        capg = VGroup(cap, lp).arrange(DOWN, buff=0.12)
        cap.align_to(lp, LEFT)
        expl = T(L["s4_expl"], 36, line_spacing=0.9)
        VGroup(head, box, q, res, capg, expl).arrange(DOWN, buff=0.4).move_to(UP * CENTER_Y)
        pw.move_to(box)
        lst.move_to(lp)

        self.vstart("S4_0")
        self.sfx("alert")
        self.play(FadeIn(head, shift=DOWN * 0.2), run_time=0.4)
        self.play(FadeIn(box), run_time=0.2)
        self.sfx("type", n=12, dur=1.2)
        self.play(AddTextLetterByLetter(pw), run_time=1.2)
        self.vend()
        self.vstart("S4_1")
        self.play(FadeIn(q), run_time=0.35)
        self.vend()
        self.vstart("S4_2")
        strike = Line(q.get_left(), q.get_right(), color=RED_, stroke_width=7)
        self.sfx("buzz")
        self.play(Create(strike), q.animate.set_opacity(0.4), box.animate.set_stroke(RED_), run_time=0.35)
        self.play(FadeIn(res, scale=1.3), run_time=0.3)
        self.vend()
        self.vstart("S4_3")
        self.play(FadeIn(lp), FadeIn(cap),
                  LaggedStart(*[FadeIn(x) for x in lst], lag_ratio=0.12), run_time=1.1)
        hit = SurroundingRectangle(lst[5], color=RED_, buff=0.07)
        self.sfx("pop")
        self.play(Create(hit), run_time=0.3)
        self.play(FadeIn(expl, shift=UP * 0.2), run_time=0.4)
        self.vend()
        self.wait(0.3)


class S5Defend(Beat):
    def build(self):
        head = T(L["s5_head"], 70, GREEN_, weight=BOLD)

        def item(num, text):
            n = T(num, 60, GREEN_, weight=BOLD, font=MONO)
            t = T(text, 36, line_spacing=0.9)
            return VGroup(n, t).arrange(RIGHT, buff=0.35, aligned_edge=UP)

        i1 = item("1", L["s5_i1"])
        ex = T(L["s5_ex"], 30, GREEN_, font=MONO)
        exb = panel(ex.width + 0.5, 0.8, GREEN_)
        exg = VGroup(exb, ex)
        i2 = item("2", L["s5_i2"])
        i3 = item("3", L["s5_i3"])
        body = VGroup(i1, exg, i2, i3).arrange(DOWN, buff=0.55, aligned_edge=LEFT)
        VGroup(head, body).arrange(DOWN, buff=0.9).move_to(UP * CENTER_Y)
        body.shift(RIGHT * (LEFT_X - body.get_left()[0]))
        exg.shift(RIGHT * (i1[1].get_left()[0] - exg.get_left()[0]))
        ex.move_to(exb)

        self.vstart("S5_0")
        self.play(FadeIn(head, shift=DOWN * 0.2), run_time=0.4)
        self.vend()
        self.vstart("S5_1")
        self.sfx("pop")
        self.play(FadeIn(i1, shift=RIGHT * 0.3), run_time=0.4)
        self.sfx("type", n=len(L["s5_ex"]) // 2, dur=1.0)
        self.play(FadeIn(exb), AddTextLetterByLetter(ex), run_time=1.0)
        self.vend()
        self.vstart("S5_2")
        self.sfx("pop")
        self.play(FadeIn(i2, shift=RIGHT * 0.3), run_time=0.4)
        self.vend()
        self.vstart("S5_3")
        self.sfx("ding")
        self.play(FadeIn(i3, shift=RIGHT * 0.3), run_time=0.4)
        self.vend()
        self.wait(0.3)

        end1 = T(L["s5_end1"], 64, weight=BOLD, line_spacing=0.9)
        end2 = T(L["s5_end2"], 42, GREEN_, line_spacing=0.9)
        VGroup(end1, end2).arrange(DOWN, buff=0.7).move_to(UP * CENTER_Y)
        self.vstart("S5_4")
        self.play(*[FadeOut(m) for m in self.mobjects], run_time=0.35)
        self.play(FadeIn(end1, shift=UP * 0.2), run_time=0.4)
        self.play(FadeIn(end2, shift=UP * 0.2), run_time=0.4)
        self.vend()
        self.wait(0.6)
