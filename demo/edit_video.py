"""Cut the live Gmail recording (Screen Recording 2026-12-02, Drive take, 2:18) into a ~80 s demo clip.

- Blurs the inbox list (other people's names, payments, the account address) and Drive's other files; keeps the
  start/end cards, compose window, Drive picker, control bar and Gmail's "Message sent" toast sharp.
- Every forecast hold plays at real time (2 s routine steps, the 8 s Send countdown: condition C); the agent's
  thinking gaps play at 3x and the prompt typing at 4x, each under a speed badge.

usage: python demo/edit_video.py RECORDING.mov OUT.mp4 [--ffmpeg PATH] [--crf 20] [--width 1920]
Times and regions below were measured on that one recording; another take needs new numbers.
"""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont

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
    (134.25, 136.9, 1),   # card returns with the agent's summary (the recording's last second shows macOS Control Center)
]
HOLD_END = 3.0            # freeze on the summary

# regions in % of the frame: (x0, x1, y0, y1); restores put the sharp original back over the blur
INBOX = (4.6, 96.0, 19.5, 100.0)
RESTORE = [
    ((28.0, 72.4, 34.2, 72.2), 0.0, 35.3),       # start card
    ((56.0, 96.0, 30.55, 98.6), 41.6, 127.2),    # compose window (from its title bar down; the row above is the security alert)
    ((14.6, 85.6, 12.0, 93.6), 84.0, 110.5),     # Drive picker
    ((40.4, 59.6, 91.6, 98.8), 35.3, 134.25),    # control bar
    ((1.4, 25.2, 90.6, 97.0), 127.3, 134.25),    # "Message sent" toast (inside it only: the row above names a person)
    ((28.0, 72.4, 25.4, 80.6), 134.25, 999.0),   # end card
    ((2.2, 12.2, 19.4, 27.4), 39.6, 41.45),      # "next · Compose" tag (over nav icons only)
    ((19.8, 56.2, 83.5, 86.9), 73.85, 75.65),    # long "next · Type 'Hi, …'" tag; opaque, hides the row under it
]
REBLUR = [((15.6, 69.8, 71.6, 88.0), 84.0, 110.5),   # Drive's "Earlier this week" thumbnails (personal files)
          ((16.0, 28.8, 41.6, 61.0), 84.0, 110.5)]   # the chosen sheet's thumbnail: classmates' names


def even(v):
    return int(round(v / 2)) * 2


def box(r, w, h):
    x0, x1, y0, y1 = r
    x, y = even(x0 / 100 * w), even(y0 / 100 * h)
    return x, y, min(even(x1 / 100 * w), w) - x, min(even(y1 / 100 * h), h) - y


def badge(text, path):
    font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 26, index=1)
    l, t, r, b = font.getbbox(text)
    w, h = r - l + 44, 52
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=(27, 30, 46, 235))
    d.text((22 - l, (h - (b - t)) / 2 - t), text, font=font, fill=(240, 138, 75, 255))
    im.save(path)
    return w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    ap.add_argument("--crf", type=int, default=20)
    ap.add_argument("--width", type=int, default=1920)
    a = ap.parse_args()
    W = a.width
    H = even(1584 * W / 2918)
    tmp = pathlib.Path(tempfile.mkdtemp())
    speeds = sorted({s for *_, s in SEGMENTS if s > 1})
    bw = {s: badge(f"{s}× speed", tmp / f"b{s}.png") for s in speeds}

    f = [f"[0:v]scale={W}:{H}:flags=lanczos,setsar=1,split=2[base][orig0]"]
    n_orig = len(RESTORE) + len(REBLUR) + 1
    f.append(f"[orig0]split={n_orig}" + "".join(f"[o{i}]" for i in range(n_orig)))
    x, y, w, h = box(INBOX, W, H)
    f.append(f"[o0]crop={w}:{h}:{x}:{y},boxblur=luma_radius=22:luma_power=3:chroma_radius=10[blur0]")
    f.append(f"[base][blur0]overlay={x}:{y}[v0]")
    cur = "v0"
    for i, (r, t0, t1) in enumerate(RESTORE, start=1):
        x, y, w, h = box(r, W, H)
        f.append(f"[o{i}]crop={w}:{h}:{x}:{y}[c{i}]")
        f.append(f"[{cur}][c{i}]overlay={x}:{y}:enable='between(t,{t0},{t1})'[v{i}]")
        cur = f"v{i}"
    for j, (r, t0, t1) in enumerate(REBLUR, start=len(RESTORE) + 1):
        x, y, w, h = box(r, W, H)
        f.append(f"[o{j}]crop={w}:{h}:{x}:{y},boxblur=luma_radius=14:luma_power=3[c{j}]")
        f.append(f"[{cur}][c{j}]overlay={x}:{y}:enable='between(t,{t0},{t1})'[v{j}]")
        cur = f"v{j}"

    f.append(f"[{cur}]split={len(SEGMENTS)}" + "".join(f"[s{k}]" for k in range(len(SEGMENTS))))
    out_t, windows = 0.0, {s: [] for s in speeds}
    for k, (t0, t1, sp) in enumerate(SEGMENTS):
        f.append(f"[s{k}]trim=start={t0}:end={t1},setpts=(PTS-STARTPTS)/{sp}[g{k}]")
        d = (t1 - t0) / sp
        if sp > 1:
            windows[sp].append((out_t, out_t + d))
        out_t += d
    f.append("".join(f"[g{k}]" for k in range(len(SEGMENTS))) + f"concat=n={len(SEGMENTS)}:v=1:a=0,"
             f"fps=30,tpad=stop_mode=clone:stop_duration={HOLD_END}[cat]")
    cur = "cat"
    for idx, sp in enumerate(speeds, start=1):
        en = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in windows[sp])
        f.append(f"[{cur}][{idx}:v]overlay={W - bw[sp] - 48}:{even(0.155 * H)}:enable='{en}':shortest=0[b{idx}]")
        cur = f"b{idx}"
    f.append(f"[{cur}]format=yuv420p[out]")

    cmd = [a.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", a.src]
    for sp in speeds:
        cmd += ["-loop", "1", "-i", str(tmp / f"b{sp}.png")]
    cmd += ["-filter_complex", ";".join(f), "-map", "[out]", "-t", f"{out_t + HOLD_END:.3f}", "-an",
            "-c:v", "libx264", "-preset", "slow", "-crf", str(a.crf), "-tune", "animation",
            "-movflags", "+faststart", a.out]
    subprocess.run(cmd, check=True)
    print(f"{a.out}: {out_t + HOLD_END:.1f} s, {W}x{H}, {pathlib.Path(a.out).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
