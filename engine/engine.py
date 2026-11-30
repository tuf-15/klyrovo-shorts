"""Beat-based shorts engine. Render with: VID=<id> manim render engine.py Video"""
from manim import *
import json, os, textwrap
from specs import VIDEOS

ROOT = os.path.dirname(os.path.abspath(__file__))
VID = os.environ.get("VID", "01_hashing")
SPEC = VIDEOS[VID]
DUR = json.load(open(f"{ROOT}/audio/{VID}/durations.json"))
PAD = 0.15

config.pixel_width = 1080
config.pixel_height = 1920
config.frame_rate = 30
config.frame_width = 9
config.frame_height = 16
config.background_color = "#0B0F14"

FONT = "Inter"
MONO = "DejaVu Sans Mono"
COL = dict(green="#39FF88", red="#FF4D5E", orange="#FFB020", white="#F2F5F7", grey="#7A8794")
GREEN_, RED_, ORANGE_, WHITE_, GREY_ = COL["green"], COL["red"], COL["orange"], COL["white"], COL["grey"]
PANEL = "#121922"
LEFT_X, RIGHT_X = -3.7, 3.5
MAXW = RIGHT_X - LEFT_X
CENTER_Y = 1.0


def fit(m, w=MAXW, h=None):
    if m.width > w:
        m.scale_to_fit_width(w)
    if h and m.height > h:
        m.scale_to_fit_height(h)
    return m


def T(s, size=40, color=WHITE_, weight=NORMAL, font=FONT, w=MAXW, wrap=True, **kw):
    def mk(txt):
        k2 = dict(kw)
        if "\n" in txt:
            k2.setdefault("line_spacing", 0.9)
        return Text(txt, font=font, font_size=size, color=color, weight=weight, **k2)
    t = mk(s)
    if wrap and font != MONO and t.width > w:
        joined = " ".join(x.strip() for x in s.split("\n") if x.strip())
        jw = Text(joined, font=font, font_size=size, weight=weight).width
        maxc = max(4, int(len(joined) * w / jw * 0.97))
        t = mk(textwrap.fill(joined, maxc, break_long_words=False, break_on_hyphens=False))
    return fit(t, w)


def panel(w, h, stroke=GREY_):
    return RoundedRectangle(width=w, height=h, corner_radius=0.22, stroke_color=stroke,
                            stroke_width=4, fill_color=PANEL, fill_opacity=1)


def hlmap(d):
    return {k: COL.get(v, v) for k, v in (d or {}).items()}


class Video(Scene):
    def construct(self):
        self.marks = []
        self.cur = None
        for i, b in enumerate(SPEC["beats"]):
            key = f"b{i}"
            t0 = self.renderer.time
            self.marks.append({"type": "voice", "key": key, "t": t0})
            dur = DUR[key] + PAD
            if self.cur is not None:
                self.play(FadeOut(self.cur, shift=UP * 0.3), run_time=0.2)
            self.cur = getattr(self, "b_" + b["type"])(b, dur - (self.renderer.time - t0))
            rest = t0 + dur - self.renderer.time
            if rest > 0.02:
                self.wait(rest)
        self.wait(0.5)
        os.makedirs(f"{ROOT}/timing", exist_ok=True)
        json.dump(self.marks, open(f"{ROOT}/timing/{VID}.json", "w"))

    def sfx(self, kind, **kw):
        self.marks.append({"type": "sfx", "kind": kind, "t": self.renderer.time, **kw})

    # ---- beat types -------------------------------------------------------
    def b_title(self, b, avail):
        font = MONO if b.get("mono") else FONT
        t = T(b["text"], b.get("size", 62) * 1.25, weight=BOLD, font=font, line_spacing=0.9,
              t2c=hlmap(b.get("hl"))).move_to(UP * CENTER_Y)
        self.sfx("pop")
        self.play(FadeIn(t, shift=UP * 0.3), run_time=0.4)
        return t

    def b_big(self, b, avail):
        col = COL.get(b.get("color", "white"))
        font = MONO if b.get("mono") else FONT
        v = T(b["value"], b.get("size", 110), col, weight=BOLD, font=font, t2c=hlmap(b.get("hl")))
        g = VGroup(v)
        if b.get("caption"):
            c = T(b["caption"], 50, COL.get(b.get("cap_color"), WHITE_ if col != WHITE_ else GREY_), line_spacing=0.9)
            g.add(c)
        g.arrange(DOWN, buff=0.6).move_to(UP * CENTER_Y)
        self.sfx({"green": "ding", "red": "buzz", "orange": "alert"}.get(b.get("color"), "pop"))
        self.play(FadeIn(v, scale=1.35), run_time=0.35)
        if len(g) > 1:
            self.play(FadeIn(g[1], shift=UP * 0.2), run_time=0.3)
        return g

    def b_transform(self, b, avail):
        p1 = panel(7.0, 1.5); t1 = T(b["inp"], 64, WHITE_, font=MONO).move_to(p1)
        fn = T(b["fn"], 42, GREY_, font=MONO)
        fnb = RoundedRectangle(width=fn.width + 0.7, height=0.9, corner_radius=0.45,
                               stroke_color=GREY_, stroke_width=3, fill_opacity=0)
        fn.move_to(fnb)
        out = T(b["out"], 46, GREEN_, font=MONO, line_spacing=0.85)
        p3 = panel(out.width + 0.7, out.height + 0.6, GREEN_)
        out.move_to(p3)
        a1, a2 = Arrow(UP * 0.4, DOWN * 0.4, color=GREY_, buff=0), Arrow(UP * 0.4, DOWN * 0.4, color=GREY_, buff=0)
        g = VGroup(VGroup(p1, t1), a1, VGroup(fnb, fn), a2, VGroup(p3, out)).arrange(DOWN, buff=0.25)
        g.move_to(UP * CENTER_Y)
        self.sfx("pop"); self.play(FadeIn(g[0]), run_time=0.3)
        self.play(GrowArrow(a1), FadeIn(g[2]), run_time=0.35)
        self.sfx("type", n=16, dur=0.9)
        self.play(GrowArrow(a2), FadeIn(p3), AddTextLetterByLetter(out), run_time=0.9)
        return g

    def b_vs(self, b, avail):
        font = MONO if b.get("mono") else FONT
        items = []
        for txt, ok in ((b["a"], b.get("a_ok")), (b["b"], b.get("b_ok"))):
            t = T(txt, 60 if not b.get("mono") else 46, WHITE_, font=font, line_spacing=0.9, w=MAXW - 1.6)
            stroke = GREY_ if ok is None else (GREEN_ if ok else RED_)
            p = panel(MAXW, t.height + 0.8, GREY_)
            t.move_to(p).align_to(p, LEFT).shift(RIGHT * 0.4)
            mark = None
            if ok is not None:
                mark = T("✓" if ok else "✗", 70, GREEN_ if ok else RED_, weight=BOLD, font=MONO)
                mark.move_to(p).align_to(p, RIGHT).shift(LEFT * 0.4)
            items.append((p, t, mark, stroke))
        cap = T(b["caption"], 50, WHITE_, weight=BOLD) if b.get("caption") else None
        grp = VGroup(*[VGroup(p, t) for p, t, _, _ in items])
        grp.arrange(DOWN, buff=0.45)
        full = VGroup(grp, cap) if cap else VGroup(grp)
        full.arrange(DOWN, buff=0.6).move_to(UP * CENTER_Y)
        for p, t, mark, _ in items:
            if mark is not None:
                mark.move_to(p).align_to(p, RIGHT).shift(LEFT * 0.4)
        self.sfx("pop"); self.play(FadeIn(grp[0], shift=RIGHT * 0.3), run_time=0.3)
        self.sfx("pop"); self.play(FadeIn(grp[1], shift=RIGHT * 0.3), run_time=0.3)
        marks = [m for _, _, m, _ in items if m is not None]
        if marks:
            self.wait(min(0.6, max(0, avail - 1.8)))
            anims = []
            for p, t, mark, stroke in items:
                if mark is not None:
                    anims += [FadeIn(mark, scale=1.5), p.animate.set_stroke(stroke)]
            self.sfx("ding" if items[-1][2] is not None and b.get("b_ok") else "buzz")
            self.play(*anims, run_time=0.3)
            full.add(*marks)
        if cap:
            self.play(FadeIn(cap, shift=UP * 0.2), run_time=0.3)
        return full

    def _spread(self, n, avail, used=0.4, lo=0.35, hi=1.4):
        return max(lo, min(hi, (avail - used - 0.6) / max(n, 1)))

    def b_flow(self, b, avail):
        nodes = []
        for s in b["nodes"]:
            t = T(s, 46, WHITE_, w=MAXW - 0.6)
            p = panel(MAXW, max(1.3, t.height + 0.55))
            t.move_to(p)
            nodes.append(VGroup(p, t))
        parts = []
        for i, n in enumerate(nodes):
            if i:
                parts.append(Arrow(UP * 0.3, DOWN * 0.3, color=GREEN_, buff=0, stroke_width=6))
            parts.append(n)
        g = VGroup(*parts).arrange(DOWN, buff=0.15).move_to(UP * CENTER_Y)
        fit(g, h=11)
        step = self._spread(len(nodes), avail)
        for i, part in enumerate(parts):
            if isinstance(part, Arrow):
                self.play(GrowArrow(part), run_time=0.15)
            else:
                self.sfx("pop")
                last = i == len(parts) - 1
                if last:
                    part[0].set_stroke(GREEN_)
                self.play(FadeIn(part, shift=DOWN * 0.15), run_time=0.25)
                rest = step - 0.4
                if rest > 0.02 and not last:
                    self.wait(rest)
        return g

    def b_term(self, b, avail):
        lines = [T(s, 38, COL[c], font=MONO, w=MAXW - 0.8, wrap=False) for s, c in b["lines"]]
        body = VGroup(*lines).arrange(DOWN, buff=0.28, aligned_edge=LEFT)
        p = panel(MAXW, body.height + 1.4, GREY_)
        dots = VGroup(*[Dot(radius=0.09, color=c) for c in (RED_, ORANGE_, GREEN_)]).arrange(RIGHT, buff=0.15)
        bar = Line(LEFT, RIGHT, color=GREY_, stroke_width=2).set_width(MAXW)
        g = VGroup(p, dots, bar, body)
        g.move_to(UP * CENTER_Y)
        dots.move_to(p.get_corner(UL) + RIGHT * 0.5 + DOWN * 0.35)
        bar.move_to(p.get_top() + DOWN * 0.7)
        body.next_to(bar, DOWN, buff=0.35).align_to(p, LEFT).shift(RIGHT * 0.4)
        self.play(FadeIn(VGroup(p, dots, bar)), run_time=0.25)
        step = self._spread(len(lines), avail, used=0.3)
        for ln in lines:
            rt = min(0.6, max(0.25, step * 0.6))
            self.sfx("type", n=max(3, len(ln.text) // 2), dur=rt)
            self.play(AddTextLetterByLetter(ln), run_time=rt)
            if step - rt > 0.02:
                self.wait(step - rt)
        return g

    def b_list(self, b, avail):
        rows = []
        mark = b.get("mark", "check")
        for s in b["items"]:
            m = T("✓" if mark == "check" else "✗", 64, GREEN_ if mark == "check" else RED_, weight=BOLD, font=MONO)
            t = T(s, 48, WHITE_, w=MAXW - 1.0)
            rows.append(VGroup(m, t).arrange(RIGHT, buff=0.35, aligned_edge=UP))
        body = VGroup(*rows).arrange(DOWN, buff=0.55, aligned_edge=LEFT)
        g = VGroup(body)
        if b.get("head"):
            h = T(b["head"], 68, GREEN_ if mark == "check" else RED_, weight=BOLD)
            g = VGroup(h, body).arrange(DOWN, buff=0.8, aligned_edge=LEFT)
        g.move_to(UP * CENTER_Y)
        g.shift(RIGHT * (LEFT_X - g.get_left()[0]))
        if b.get("head"):
            self.play(FadeIn(g[0], shift=DOWN * 0.2), run_time=0.3)
        step = self._spread(len(rows), avail, used=0.3)
        for r in rows:
            self.sfx("pop")
            self.play(FadeIn(r, shift=RIGHT * 0.3), run_time=0.3)
            if step - 0.3 > 0.02:
                self.wait(step - 0.3)
        return g

    def b_bits(self, b, avail):
        ch = T(b["char"], 160, WHITE_, weight=BOLD)
        eq = T(f"= {b['num']}", 90, GREEN_, weight=BOLD, font=MONO)
        top = VGroup(ch, eq).arrange(RIGHT, buff=0.5)
        boxes = VGroup()
        for bit in b["bits"]:
            sq = RoundedRectangle(width=0.8, height=1.1, corner_radius=0.12, stroke_color=GREY_,
                                  stroke_width=3, fill_color=PANEL, fill_opacity=1)
            d = T(bit, 54, GREY_, font=MONO, weight=BOLD).move_to(sq)
            boxes.add(VGroup(sq, d))
        boxes.arrange(RIGHT, buff=0.08)
        fit(boxes)
        lab = T("in binary", 46, GREY_)
        g = VGroup(top, lab, boxes).arrange(DOWN, buff=0.6).move_to(UP * CENTER_Y)
        self.sfx("pop")
        self.play(FadeIn(top, scale=1.2), run_time=0.35)
        self.play(FadeIn(lab), FadeIn(boxes), run_time=0.3)
        self.sfx("ticks", dur=1.2)
        anims = []
        for bit, box in zip(b["bits"], boxes):
            if bit == "1":
                anims.append(AnimationGroup(box[0].animate.set_fill(GREEN_, 0.25).set_stroke(GREEN_),
                                            box[1].animate.set_color(GREEN_)))
            else:
                anims.append(box[1].animate.set_color(WHITE_))
        self.play(LaggedStart(*anims, lag_ratio=0.15), run_time=1.2)
        return g

    def b_cta(self, b, avail):
        e1 = T(b["end1"], 80, weight=BOLD, line_spacing=0.9)
        e2 = T(b["end2"], 52, GREEN_, line_spacing=0.9)
        g = VGroup(e1, e2).arrange(DOWN, buff=0.7).move_to(UP * CENTER_Y)
        self.sfx("ding")
        self.play(FadeIn(e1, shift=UP * 0.2), run_time=0.35)
        self.play(FadeIn(e2, shift=UP * 0.2), run_time=0.35)
        return g
