"""Small video helpers for chaining AI video clips (PyAV + NumPy + Pillow).

  python vidtools.py info      in.mp4                   duration, fps, size, audio
  python vidtools.py lastframe in.mp4 out.png           save the final frame
  python vidtools.py sharpest  in.mp4 out.png [--from 0.75]
                                                        sharpest frame in the last part of a clip
  python vidtools.py trim      in.mp4 out.mp4 END_FRAME keep frames 0..END_FRAME (+ matching audio)
  python vidtools.py concat    out.mp4 a.mp4 b.mp4 ...  join clips, re-encoded H.264/AAC
  python vidtools.py sheet     in.mp4 out.jpg [--n 8]   contact sheet of evenly spaced frames

Typical image-to-video chaining: render clip 1, take its lastframe (or sharpest
frame) as the start image of clip 2, and so on; then concat. concat drops the
first frame of every later clip because it repeats the previous clip's last frame.

The ComfyUI portable build already ships these packages, so you can run it with
python_embeded\\python.exe; otherwise: pip install av numpy pillow
"""
import argparse
from fractions import Fraction

import av
from PIL import Image


def info(src):
    with av.open(src) as c:
        v = c.streams.video[0]
        n = sum(1 for _ in c.decode(video=0))
        print(f"{src}: {v.width}x{v.height} {float(v.average_rate):.2f}fps {n} frames "
              f"= {n / float(v.average_rate):.2f}s, audio={'yes' if c.streams.audio else 'no'}")


def lastframe(src, dst):
    last = None
    with av.open(src) as c:
        for f in c.decode(video=0):
            last = f
    if last is None:
        raise SystemExit(f"{src}: no video frames")
    last.to_image().save(dst)
    print(f"saved {dst} ({last.width}x{last.height})")


def sharpest(src, dst, from_frac=0.75):
    """Pick the sharpest frame (highest Laplacian variance) after from_frac of the clip."""
    with av.open(src) as c:
        frames = [f.to_ndarray(format="rgb24") for f in c.decode(video=0)]
    start = min(int(len(frames) * from_frac), len(frames) - 1)
    best, best_i = -1.0, start
    for i in range(start, len(frames)):
        g = frames[i].mean(axis=2)
        lap = 4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
        v = float(lap.var())
        if v > best:
            best, best_i = v, i
    Image.fromarray(frames[best_i]).save(dst)
    print(f"sharpest frame {best_i}/{len(frames) - 1} var={best:.1f} -> {dst}")
    return best_i


def _open_writer(dst, fps, w, h, rate, crf="17"):
    out = av.open(dst, "w")
    vs = out.add_stream("libx264", rate=fps)
    vs.width, vs.height, vs.pix_fmt = w, h, "yuv420p"
    vs.options = {"crf": crf, "preset": "medium"}
    as_ = out.add_stream("aac", rate=rate) if rate else None
    return out, vs, as_


def _flush(out, vs, as_):
    for p in vs.encode():
        out.mux(p)
    if as_:
        for p in as_.encode():
            out.mux(p)
    out.close()


def trim(src, dst, end_frame):
    """Keep frames 0..end_frame (inclusive) and the matching audio."""
    with av.open(src) as c:
        v = c.streams.video[0]
        fps = Fraction(v.average_rate).limit_denominator(1000)
        w, h = v.width, v.height
        rate = c.streams.audio[0].rate if c.streams.audio else None
    end_t = (end_frame + 1) / float(fps)
    out, vs, as_ = _open_writer(dst, fps, w, h, rate)
    with av.open(src) as c:
        for k, f in enumerate(c.decode(video=0)):
            if k > end_frame:
                break
            nf = av.VideoFrame.from_ndarray(f.to_ndarray(format="rgb24"), format="rgb24")
            nf.pts = k
            for p in vs.encode(nf):
                out.mux(p)
    if as_:
        with av.open(src) as c:
            res = av.AudioResampler(format="fltp", layout="stereo", rate=rate)
            done = 0
            for f in c.decode(audio=0):
                for rf in res.resample(f):
                    if done / rate >= end_t:
                        break
                    done += rf.samples
                    rf.pts = None
                    for p in as_.encode(rf):
                        out.mux(p)
    _flush(out, vs, as_)
    info(dst)


def concat(dst, srcs, skip_first=1):
    """Join clips; later clips drop their first skip_first frames (they repeat the previous last frame)."""
    with av.open(srcs[0]) as c0:
        v0 = c0.streams.video[0]
        fps = Fraction(v0.average_rate).limit_denominator(1000)
        w, h = v0.width, v0.height
        rate = (c0.streams.audio[0].rate or 48000) if c0.streams.audio else None
    out, vs, as_ = _open_writer(dst, fps, w, h, rate)
    vi = 0
    for idx, src in enumerate(srcs):
        with av.open(src) as c:
            for k, f in enumerate(c.decode(video=0)):
                if idx > 0 and k < skip_first:
                    continue
                nf = av.VideoFrame.from_ndarray(f.to_ndarray(format="rgb24"), format="rgb24")
                if (nf.width, nf.height) != (w, h):
                    nf = nf.reformat(width=w, height=h)
                nf.pts = vi
                vi += 1
                for p in vs.encode(nf):
                    out.mux(p)
        if as_:
            with av.open(src) as c:
                if c.streams.audio:
                    res = av.AudioResampler(format="fltp", layout="stereo", rate=rate)
                    for f in c.decode(audio=0):
                        for rf in res.resample(f):
                            rf.pts = None
                            for p in as_.encode(rf):
                                out.mux(p)
    _flush(out, vs, as_)
    info(dst)


def sheet(src, dst, n=8):
    with av.open(src) as c:
        frames = [f.to_image() for f in c.decode(video=0)]
    n = max(1, min(n, len(frames)))
    idx = [round(i * (len(frames) - 1) / max(n - 1, 1)) for i in range(n)]
    w = 640
    h = round(w * frames[0].height / frames[0].width)
    cols = min(4, n)
    s = Image.new("RGB", (w * cols, h * ((n + cols - 1) // cols)))
    for k, i in enumerate(idx):
        s.paste(frames[i].resize((w, h)), ((k % cols) * w, (k // cols) * h))
    s.save(dst, quality=85)
    print(f"sheet frames {idx} -> {dst}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info"); s.add_argument("src")
    s = sub.add_parser("lastframe"); s.add_argument("src"); s.add_argument("dst")
    s = sub.add_parser("sharpest"); s.add_argument("src"); s.add_argument("dst")
    s.add_argument("--from", dest="from_frac", type=float, default=0.75)
    s = sub.add_parser("trim"); s.add_argument("src"); s.add_argument("dst"); s.add_argument("end_frame", type=int)
    s = sub.add_parser("concat"); s.add_argument("dst"); s.add_argument("srcs", nargs="+")
    s = sub.add_parser("sheet"); s.add_argument("src"); s.add_argument("dst"); s.add_argument("--n", type=int, default=8)
    a = p.parse_args()

    if a.cmd == "info":
        info(a.src)
    elif a.cmd == "lastframe":
        lastframe(a.src, a.dst)
    elif a.cmd == "sharpest":
        sharpest(a.src, a.dst, a.from_frac)
    elif a.cmd == "trim":
        trim(a.src, a.dst, a.end_frame)
    elif a.cmd == "concat":
        concat(a.dst, a.srcs)
    elif a.cmd == "sheet":
        sheet(a.src, a.dst, a.n)


if __name__ == "__main__":
    main()
