"""Cut the live Gmail recording (Screen Recording 2026-12-02, Drive take, 2:18) into a ~80 s demo clip.

- Privacy: the inbox list (other people's names, payments, the account address), Gmail's contact suggestions and
  every Drive thumbnail are blurred. The start/end cards, compose window, Drive picker header, Gmail's toast and the
  whole forecast overlay (tags, grey "done" notes, ghost cursor, countdowns, the control bar) stay sharp. The overlay
  is found in every frame by colour and shape, so a tag or a long status line is never cut off and the sharp area
  hugs it; the picker, its selection bar, the toast and the cards are found by what they look like, so nothing
  sharp shows before a window opens or after it closes.
- Timing: every forecast hold plays at real time (2 s routine steps, the 8 s Send countdown: condition C); the
  agent's thinking gaps play at 3x and the prompt typing at 4x, each under a speed badge.

Pipeline: ffmpeg retimes and scales -> raw RGB frames -> numpy/PIL/scipy compositing -> ffmpeg x264.
usage: python demo/edit_video.py RECORDING.mov OUT.mp4 [--ffmpeg PATH] [--crf 20]   (needs numpy, pillow, scipy)
Times, regions and colours below were measured on that one recording; another take needs new numbers.
"""
import argparse
import shutil
import subprocess
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

# (start, end, speed) on the recording's clock; forecast holds are the 1x stretches
SEGMENTS = [
    (0.0, 33.0, 4),       # typing the prompt on the start card
    (33.0, 35.3, 1),      # finished prompt, Start pressed
    (35.3, 39.5, 3),      # thinking
    (39.5, 41.6, 1),      # next: Compose (2 s hold)
    (41.6, 51.5, 3),      # compose opens, thinking
    (51.5, 75.8, 1),      # To, address, Return, Subject, body: one forecast after another
    (75.8, 82.0, 3),
    (82.0, 84.0, 1),      # next: Insert files using Drive
    (84.0, 90.75, 3),     # picker loads
    (90.75, 92.75, 1),
    (92.75, 100.0, 3),
    (100.0, 102.0, 1),
    (102.0, 108.5, 3),
    (108.5, 110.5, 1),    # Add as link
    (110.5, 118.75, 3),
    (118.75, 130.0, 1),   # next: Send, held 8 s (risky), then Sending / Message sent
    (130.0, 134.25, 3),
    (134.25, 136.9, 1),   # card returns with the agent's summary (from 137.1 s the recording shows macOS Control Center)
]
HOLD_END = 3.0            # freeze on the summary
W, H, FPS = 1920, 1042, 30

# regions in % of the frame: (x0, x1, y0, y1)
INBOX = (4.6, 96.0, 19.5, 100.0)                  # blurred unless something below keeps it sharp
START_CARD = (28.2, 72.1, 34.6, 71.6)
END_CARD = (28.2, 72.1, 25.9, 80.0)
COMPOSE = (56.3, 95.5, 30.55, 98.2)               # the row above it is a security alert
COMPOSE_OPEN = (41.75, 126.95)                     # recording clock; checked against the Send button near both ends
COMPOSE_BESIDE_PICKER = [(85.3, 95.5, 30.55, 98.2), (56.3, 95.5, 93.2, 98.2)]
SUGGESTIONS = (58.6, 88.2, 39.6, 76.5)             # Gmail's contact suggestions under To (src ~57.1-57.7)
PICKER_TEXT = [(14.9, 85.3, 12.0, 36.6),          # title, search, tabs, view toggle
               (15.5, 22.0, 36.6, 40.2),          # "Today"
               (15.9, 28.9, 60.6, 66.2),          # the chosen file's name row (its thumbnail stays blurred)
               (15.5, 29.0, 67.6, 71.2)]          # "Earlier this week" (the files under it stay blurred)
PICKER_X = (14.9, 85.3)
SELBAR_RGB = (203, 221, 251)                       # "1 selected · Add as attachment · Add as link" (slides up)
BAR_BAND = (956, 1022)                             # control bar's rows at 1042 px, white rim included
DONE_RGB = (219, 225, 230)                         # grey "done" note as recorded (#e4e6ec in the overlay's CSS)


def px(r):
    x0, x1, y0, y1 = r
    return round(x0 / 100 * W), round(y0 / 100 * H), round(x1 / 100 * W), round(y1 / 100 * H)


def mask(rects, radius=0, feather=1.2):
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    for r in rects:
        d.rounded_rectangle(px(r), radius=radius, fill=255)
    return np.asarray(im.filter(ImageFilter.GaussianBlur(feather)), np.float32) / 255


def region(a, r):
    x0, y0, x1, y1 = px(r)
    return a[y0:y1, x0:x1]


def badge(text):
    font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 26, index=1)
    l, t, r, b = font.getbbox(text)
    w, h = r - l + 44, 52
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=(27, 30, 46, 235))
    d.text((22 - l, (h - (b - t)) / 2 - t), text, font=font, fill=(240, 138, 75, 255))
    a = np.asarray(im, np.float32)
    return a[..., :3], a[..., 3:] / 255


def timeline():
    """Output frame index -> (source time, speed)."""
    starts, t = [], 0.0
    for s0, s1, sp in SEGMENTS:
        starts.append(t)
        t += (s1 - s0) / sp
    total = t

    def src(k):
        to = k / FPS
        for (s0, s1, sp), o in zip(reversed(SEGMENTS), reversed(starts)):
            if to >= o:
                return min(s0 + (to - o) * sp, s1), (sp if to < total else 1)
        return 0.0, SEGMENTS[0][2]
    return src, total


def longest_run(flags):
    """(start, stop) of the longest run of True in a 1-D array, or None."""
    best, start = None, None
    for i, f in enumerate(list(flags) + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if best is None or i - start > best[1] - best[0]:
                best = (start, i)
            start = None
    return best


class Scene:
    """What is on screen in one frame, read from the frame itself."""

    def __init__(self, a, t):
        g = a.astype(np.int16)
        self.card = region(g, (8, 20, 40, 60)).mean() < 150              # card backdrop dims the page
        self.start_card = self.card and t < 40
        self.end_card = self.card and t > 130
        strip = region(g, (15.3, 15.9, 40, 85))
        self.picker = 83.5 < t < 111 and strip.std() < 8 and 220 < strip.mean() < 245
        # the compose window is fixed in place; the long status bar can cover its Send button, so only the moments
        # it opens and closes (bar short then) are read from the button
        s = region(g, (58, 61, 93.5, 95.5))
        send_blue = ((s[..., 2] > 170) & (s[..., 0] < 90) & (s[..., 1] > 50) & (s[..., 1] < 140)).mean() > 0.3
        t0, t1 = COMPOSE_OPEN
        inside = t0 + 0.1 <= t <= t1 - 0.1
        near = t0 - 0.15 < t < t0 + 0.1 or t1 - 0.1 < t < t1 + 0.15
        self.compose = not self.picker and not self.card and (inside or (near and send_blue))
        # several contact suggestions under To (a second avatar below the first)
        av = g[515:545, 1155:1185].mean(2)
        self.suggestions = self.compose and 55 < t < 61 and (av < 110).mean() > 0.3
        # file list rendered (not the grey placeholder grid): the "Earlier this week" heading has dark text
        self.loaded = self.picker and (region(g, PICKER_TEXT[3]).mean(2) < 120).mean() > 0.005
        self.selbar = None                                                 # rows of the picker's selection bar
        if self.picker:
            y0, y1 = round(0.84 * H), round(0.94 * H)
            rows = g[y0:y1, round(0.18 * W):round(0.35 * W)] - np.array(SELBAR_RGB)   # left of any status bar
            run = longest_run((np.abs(rows).max(2) < 10).mean(1) > 0.6)
            if run and run[1] - run[0] > 10:
                self.selbar = y0 + run[0], y0 + run[1]
        self.toast = None                                                  # Gmail's toast, (x0, y0, x1, y1) px
        if t > 126.5 and not self.card:
            c = g[round(0.88 * H):round(0.99 * H), :round(0.40 * W)]
            box = (c.mean(2) < 60) & (c[..., 2] - c[..., 0] < 10)        # near-black, not the navy control bar
            solid = ndimage.binary_erosion(box, structure=np.ones((1, 41))).sum(1) > 100   # fill, not text lines
            rows = (solid.argmax(), len(solid) - solid[::-1].argmax()) if solid.any() else None
            if rows and rows[1] - rows[0] > 30:
                cols = longest_run(box[rows[0]:rows[1]].mean(0) > 0.5)
                if cols and cols[1] - cols[0] > 100:
                    y = round(0.88 * H)
                    self.toast = cols[0], y + rows[0], cols[1], y + rows[1]

    def key(self):
        return self.start_card, self.end_card, self.picker, self.loaded, self.compose, self.selbar, self.suggestions


def overlay_keep(a):
    """Forecast overlay in this frame: orange tags/cursor/countdowns and the navy control bar -> soft mask."""
    h = a[::2, ::2].astype(np.int16)
    r, g, b = h[..., 0], h[..., 1], h[..., 2]
    orange = (r > 200) & (g > 85) & (g < 185) & (b < 140) & (r - b > 90)
    x0, y0, x1, y1 = (v // 2 for v in px(INBOX))
    orange[:y0], orange[:, :x0], orange[:, x1:] = False, False, False
    m = Image.fromarray((orange * 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(2))
    m = m.point(lambda v: 255 if v > 70 else 0).filter(ImageFilter.MaxFilter(5))
    keep = np.asarray(m.resize((W, H), Image.NEAREST).filter(ImageFilter.GaussianBlur(1.5)), np.float32) / 255

    # grey "done" notes: the tag after its action, a ~30 px high pill of one flat grey
    y_in = round(INBOX[2] / 100 * H)
    g = a[y_in:].astype(np.int16)
    grey = (np.abs(g - np.array(DONE_RGB)).max(2) <= 4)
    lab, _ = ndimage.label(ndimage.binary_closing(grey, structure=np.ones((5, 9))))
    pills = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(pills)
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        own = lab[sl] == i
        if 24 <= h <= 38 and w >= 60 and own.mean() > 0.6:
            rows = np.where(own.mean(1) > 0.5)[0]           # the pill's own rows, not text that touches its edge
            d.rounded_rectangle((sl[1].start - 1, y_in + sl[0].start + rows[0], sl[1].stop,
                                 y_in + sl[0].start + rows[-1]), radius=5, fill=255)
    keep = np.maximum(keep, np.asarray(pills.filter(ImageFilter.GaussianBlur(0.7)), np.float32) / 255)

    # control bar: navy pill centred at the bottom; its width changes with the status text
    yb0, yb1 = BAR_BAND
    fill = a[yb0 + 8:yb1 - 8, round(.15 * W):round(.85 * W)].astype(np.int16)
    navy = ((np.abs(fill[..., 0] - 24) < 12) & (np.abs(fill[..., 1] - 28) < 12) & (np.abs(fill[..., 2] - 42) < 14)
            & (fill[..., 2] - fill[..., 0] >= 12)).mean(0) > 0.08
    cols = np.where(navy)[0] + round(.15 * W)
    if len(cols) > 60:
        spans, s, p = [], cols[0], cols[0]
        for c in cols[1:]:
            if c - p > 40:
                spans.append((s, p))
                s = c
            p = c
        spans.append((s, p))
        s, e = min(spans, key=lambda sp: 0 if sp[0] <= W / 2 <= sp[1] else min(abs(sp[0] - W / 2), abs(sp[1] - W / 2)))
        if e - s > 150:
            im = Image.new("L", (W, H), 0)
            ImageDraw.Draw(im).rounded_rectangle((s - 4, yb0, e + 4, yb1), radius=(yb1 - yb0) // 2, fill=255)
            keep = np.maximum(keep, np.asarray(im.filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255)
    return keep


class Compositor:
    """One output frame: the inbox blurred, minus whatever on screen should stay sharp; speed badge on top."""

    def __init__(self):
        self.inbox = mask([INBOX], feather=4)
        self.parts = {"start": mask([START_CARD], radius=12), "end": mask([END_CARD], radius=12),
                      "compose": mask([COMPOSE], radius=8), "beside": mask(COMPOSE_BESIDE_PICKER),
                      "header": mask(PICKER_TEXT[:1]), "labels": mask(PICKER_TEXT[1:])}
        self.suggestions = mask([SUGGESTIONS], radius=8, feather=3)
        self.badges = {sp: badge(f"{sp}× speed") for _, _, sp in SEGMENTS if sp > 1}
        self.cache = {}
        self.toast = None             # Gmail's toast stays put under the end card's backdrop, where it reads darker

    def __call__(self, frame, t, sp):
        sc = Scene(frame, t)
        if sc.toast:
            self.toast = sc.toast
        elif sc.end_card and self.toast:
            sc.toast = self.toast
        if sc.key() not in self.cache:
            keep = np.zeros((H, W), np.float32)
            for on, name in ((sc.start_card, "start"), (sc.end_card, "end"), (sc.compose, "compose"),
                             (sc.picker, "beside"), (sc.picker, "header"), (sc.loaded, "labels")):
                if on:
                    keep = np.maximum(keep, self.parts[name])
            if sc.selbar:
                x0, x1 = (round(v / 100 * W) for v in PICKER_X)
                keep[sc.selbar[0]:sc.selbar[1], x0:x1] = 1
            self.cache[sc.key()] = self.inbox * (1 - keep)
        m = self.cache[sc.key()]
        if sc.toast:
            im = Image.new("L", (W, H), 0)
            ImageDraw.Draw(im).rounded_rectangle(sc.toast, radius=5, fill=255)
            m = m * (1 - np.asarray(im.filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255)
        if not sc.card:
            m = m * (1 - overlay_keep(frame))
        if sc.suggestions:
            m = np.maximum(m, self.suggestions)
        small = Image.fromarray(frame).resize((W // 4, H // 4), Image.BOX).filter(ImageFilter.GaussianBlur(3.5))
        blur = np.asarray(small.resize((W, H), Image.BILINEAR), np.float32)
        out = frame + (blur - frame) * m[..., None]
        if sp > 1:
            rgb, alpha = self.badges[sp]
            bh, bw = alpha.shape[:2]
            x, y = W - bw - 48, round(0.155 * H)
            out[y:y + bh, x:x + bw] = out[y:y + bh, x:x + bw] * (1 - alpha) + rgb * alpha
        return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    ap.add_argument("--crf", type=int, default=20)
    a = ap.parse_args()
    src_of, total = timeline()
    n_frames = round((total + HOLD_END) * FPS)

    f = [f"[0:v]scale={W}:{H}:flags=lanczos,setsar=1,split={len(SEGMENTS)}" + "".join(f"[s{k}]" for k in range(len(SEGMENTS)))]
    for k, (t0, t1, sp) in enumerate(SEGMENTS):
        f.append(f"[s{k}]trim=start={t0}:end={t1},setpts=(PTS-STARTPTS)/{sp}[g{k}]")
    f.append("".join(f"[g{k}]" for k in range(len(SEGMENTS))) + f"concat=n={len(SEGMENTS)}:v=1:a=0,"
             f"fps={FPS},tpad=stop_mode=clone:stop_duration={HOLD_END},format=rgb24[out]")
    dec = subprocess.Popen([a.ffmpeg, "-hide_banner", "-loglevel", "error", "-i", a.src, "-filter_complex", ";".join(f),
                            "-map", "[out]", "-frames:v", str(n_frames), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen([a.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-preset", "slow",
                            "-crf", str(a.crf), "-tune", "animation", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                            a.out], stdin=subprocess.PIPE)

    comp, size, t_start = Compositor(), W * H * 3, time.time()
    for k in range(n_frames):
        raw = dec.stdout.read(size)
        if len(raw) < size:
            break
        t, sp = src_of(k)
        enc.stdin.write(comp(np.frombuffer(raw, np.uint8).reshape(H, W, 3), t, sp).tobytes())
        if k % 300 == 0:
            print(f"frame {k}/{n_frames}  src {t:6.2f}s  {time.time() - t_start:5.0f}s", flush=True)
    enc.stdin.close()
    enc.wait()
    dec.wait()
    print(f"{a.out}: {n_frames / FPS:.1f} s, {W}x{H}")


if __name__ == "__main__":
    main()
