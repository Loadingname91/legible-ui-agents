"""Cut the live Amazon recording (Screen Recording 2026-12-02 at 1.38.38 AM, 1:04) into a ~44 s demo clip.

- Blurs the delivery location (city and ZIP) wherever it shows: the header line and the product page's buy box.
  Both are found in every frame by template matching, so the blur follows page loads and scrolls; nothing else is
  blurred (the profile is signed out, so the page shows no account data).
- Every forecast hold plays at real time (2 s routine steps, the 8 s "Proceed to checkout" countdown: condition C);
  page loads and the agent's thinking play at 4x, the checkout page at 2x, each under a speed badge.
- Opens with the task as a caption and ends on the agent's summary card, cut before macOS Control Center opens.

usage: python demo/edit_amazon.py RECORDING.mov OUT.mp4 [--ffmpeg PATH] [--crf 20]
Times and regions below were measured on that one recording; another take needs new numbers.
"""
import argparse
import shutil
import subprocess
import sys
import textwrap

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.signal import fftconvolve

W, H, FPS = 1920, 1034, 30
SEGMENTS = [                 # (source start s, end s, speed)
    (0.4, 4.2, 4),           # thinking
    (4.2, 13.9, 1),          # Search Amazon, Type "power bank", Return
    (13.9, 22.6, 4),         # results load, reading the page, thinking
    (22.6, 26.0, 1),         # the INIU product link
    (26.0, 32.8, 4),         # product page load, reading, thinking
    (32.8, 36.2, 1),         # Add to cart
    (36.2, 42.7, 4),         # cart page, thinking
    (42.7, 52.3, 1),         # Proceed to checkout: the 8 s countdown
    (52.3, 58.9, 2),         # checkout lands on Amazon's "I am human" check; the agent leaves it to the person
    (58.9, 62.8, 1),         # summary card (Control Center opens at 63.0)
]
HOLD_END = 4.0               # freeze on the summary card
TASK = ('Find a power bank on Amazon with a rating of 4.0 stars or higher and at least 10,000 ratings (or a "10K+ '
        'bought in past month" label). Pick the best match, open it, add it to the cart, then proceed to checkout.')
CAPTION = (0.2, 6.4)         # output seconds the task caption shows

# Private lines, as (source time of a clean view, x0, y0, x1, y1) at 1920x1034, and where to look for them.
LOCATIONS = {
    "header": dict(ref=(2.0, 203, 83, 423, 101), search=(180, 0, 460, 420)),       # "Delivering to <city> <ZIP>"
    "buybox": dict(ref=(30.0, 1638, 992, 1886, 1011), search=(1600, 0, 1918, H)),  # same line in the buy box
}
MATCH, FILL = 0.50, 4        # NCC needed; frames a detection is carried over to cover flicker
PAD = (6, 3)                 # blur this far past the matched line


def frame_at(ffmpeg, src, t):
    raw = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{t}", "-i", src, "-frames:v", "1",
                          "-vf", f"scale={W}:{H}:flags=lanczos", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3)


def gray(a):
    return a.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)


def ncc(img, tpl):
    """Normalized cross-correlation of tpl over img (valid positions)."""
    img, tpl = img.astype(np.float64), tpl.astype(np.float64)
    th, tw = tpl.shape
    t = tpl - tpl.mean()
    tn = float(np.sqrt((t * t).sum())) or 1.0
    num = fftconvolve(img, t[::-1, ::-1], mode="valid")
    ii = np.pad(img, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    i2 = np.pad(img * img, ((1, 0), (1, 0))).cumsum(0).cumsum(1)

    def win(s):
        return s[th + 1 - 1:, tw:][: num.shape[0], : num.shape[1]] - s[:-th, tw:][: num.shape[0], : num.shape[1]] \
            - s[th:, :-tw][: num.shape[0], : num.shape[1]] + s[:-th, :-tw][: num.shape[0], : num.shape[1]]

    n = th * tw
    var = win(i2) - win(ii) ** 2 / n
    flat = var < n * 16.0                        # window std under 4 grey levels: no text there
    r = num / (np.sqrt(np.maximum(var, 1.0)) * tn)
    r[flat] = 0.0
    return r


class Finder:
    def __init__(self, ffmpeg, src):
        self.tpl = {}
        for name, spec in LOCATIONS.items():
            t, x0, y0, x1, y1 = spec["ref"]
            self.tpl[name] = gray(frame_at(ffmpeg, src, t))[y0:y1, x0:x1]

    def find(self, g):
        """{name: (x0, y0, x1, y1)} of each private line visible in gray frame g."""
        out = {}
        for name, spec in LOCATIONS.items():
            tpl = self.tpl[name]
            th, tw = tpl.shape
            sx0, sy0, sx1, sy1 = spec["search"]
            region = g[sy0:sy1, sx0:sx1]
            region = np.pad(region, ((th // 2, th // 2), (0, 0)), mode="edge")   # lines half off the top or bottom
            r = ncc(region, tpl)
            y, x = np.unravel_index(int(np.argmax(r)), r.shape)
            if r[y, x] >= MATCH:
                x0, y0 = sx0 + x, sy0 + y - th // 2
                out[name] = (x0, y0, x0 + tw, y0 + th, float(r[y, x]))
        return out


def blur_boxes(a, boxes):
    """Soften each box (feathered edge) so the text can't be read."""
    if not boxes:
        return a
    im = Image.fromarray(a)
    for x0, y0, x1, y1 in boxes:
        px, py = PAD
        x0, y0, x1, y1 = max(0, x0 - px), max(0, y0 - py), min(W, x1 + px), min(H, y1 + py)
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        m = 12
        cx0, cy0, cx1, cy1 = max(0, x0 - m), max(0, y0 - m), min(W, x1 + m), min(H, y1 + m)
        crop = im.crop((cx0, cy0, cx1, cy1))
        small = crop.resize((max(1, crop.width // 8), max(1, crop.height // 8)), Image.BOX)
        soft = small.resize(crop.size, Image.BILINEAR).filter(ImageFilter.GaussianBlur(4))
        mask = Image.new("L", crop.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([x0 - cx0, y0 - cy0, x1 - cx0 - 1, y1 - cy0 - 1], radius=5, fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(2.5))
        im.paste(Image.composite(soft, crop, mask), (cx0, cy0))
    return np.asarray(im)


def badge(text):
    font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 26, index=1)
    l, t, r, b = font.getbbox(text)
    w, h = r - l + 44, 52
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=(27, 30, 46, 235))
    d.text((22 - l, (h - (b - t)) / 2 - t), text, font=font, fill=(240, 138, 75, 255))
    return im


def caption():
    label = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 22, index=1)
    body = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 25)
    lines = textwrap.wrap(f"“{TASK}”", 52)
    w, lh, pad = 700, 33, 26
    h = pad * 2 + 34 + lh * len(lines)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=18, fill=(21, 26, 46, 238))
    d.text((pad, pad - 2), "TASK TYPED ON THE CARD", font=label, fill=(240, 138, 75, 255))
    for i, line in enumerate(lines):
        d.text((pad, pad + 34 + i * lh), line, font=body, fill=(246, 243, 236, 255))
    return im


def retime_cmd(ffmpeg, src):
    n = len(SEGMENTS)
    f = [f"[0:v]scale={W}:{H}:flags=lanczos,setsar=1,split={n}" + "".join(f"[s{i}]" for i in range(n))]
    for i, (a, b, s) in enumerate(SEGMENTS):
        f.append(f"[s{i}]trim=start={a}:end={b},setpts=(PTS-STARTPTS)/{s}[v{i}]")
    f.append("".join(f"[v{i}]" for i in range(n)) +
             f"concat=n={n}:v=1:a=0,fps={FPS},tpad=stop_mode=clone:stop_duration={HOLD_END}[out]")
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", src, "-filter_complex", ";".join(f),
            "-map", "[out]", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]


def frames(ffmpeg, src):
    p = subprocess.Popen(retime_cmd(ffmpeg, src), stdout=subprocess.PIPE)
    size = W * H * 3
    while True:
        buf = p.stdout.read(size)
        if len(buf) < size:
            break
        yield np.frombuffer(buf, np.uint8).reshape(H, W, 3)
    p.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    ap.add_argument("--crf", type=int, default=20)
    a = ap.parse_args()

    finder = Finder(a.ffmpeg, a.src)
    found = []                                   # pass 1: where the private lines are in each output frame
    for fr in frames(a.ffmpeg, a.src):
        found.append(finder.find(gray(fr)))
    n = len(found)
    boxes = [[] for _ in range(n)]
    for name in LOCATIONS:
        hits = [i for i in range(n) if name in found[i]]
        for i in range(n):
            if name in found[i]:
                boxes[i].append(found[i][name][:4])
                continue
            near = [j for j in hits if abs(j - i) <= FILL]
            if near:
                boxes[i].append(found[min(near, key=lambda j: abs(j - i))][name][:4])
    for name in LOCATIONS:
        print(f"{name}: in {sum(name in f for f in found)} of {n} frames", file=sys.stderr)

    t, spans = 0.0, []                           # output time of each segment, for the badges
    for s0, s1, sp in SEGMENTS:
        d = (s1 - s0) / sp
        if sp > 1:
            spans.append((t, t + d, sp))
        t += d
    badges = {sp: badge(f"{sp}× speed") for *_, sp in spans}
    cap = caption()

    enc = subprocess.Popen([a.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
                            "-c:v", "libx264", "-preset", "slow", "-crf", str(a.crf), "-tune", "animation",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart", a.out], stdin=subprocess.PIPE)
    for i, fr in enumerate(frames(a.ffmpeg, a.src)):   # pass 2: blur, badges, caption, encode
        if i >= n:
            break
        out = Image.fromarray(blur_boxes(fr, boxes[i])).convert("RGBA")
        ts = i / FPS
        for s0, s1, sp in spans:
            if s0 <= ts < s1:
                b = badges[sp]
                out.alpha_composite(b, (W - b.width - 48, int(0.155 * H) // 2 * 2))
        c0, c1 = CAPTION
        if c0 <= ts < c1:
            k = min(1.0, (ts - c0) / 0.3, (c1 - ts) / 0.3)
            c = cap.copy()
            c.putalpha(c.getchannel("A").point(lambda v: int(v * k)))
            out.alpha_composite(c, (40, H - cap.height - 150))
        enc.stdin.write(out.convert("RGB").tobytes())
    enc.stdin.close()
    enc.wait()
    print(f"{a.out}: {n / FPS:.1f} s, {W}x{H}", file=sys.stderr)


if __name__ == "__main__":
    main()
