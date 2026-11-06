"""Rows of frames at equal loop fractions, one row per clip. Each row is cropped to the area
the person covers over the whole clip (plus a margin), so a landscape reference and a
portrait clip show the body at the same size.

    python compare_rows.py OUT.png N "label=clip.mp4" ["label=clip.mp4" ...]
"""
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

out, n, specs = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
ROW_H = 320


def person_box(im, tol=24):
    """Bounding box of pixels that differ from the background (the corner colour)."""
    px = im.load()
    bg = px[0, 0]
    w, h = im.size
    mask = Image.new("L", (w, h))
    mp = mask.load()
    step = 2
    for y in range(0, h, step):
        for x in range(0, w, step):
            p = px[x, y]
            if max(abs(p[0] - bg[0]), abs(p[1] - bg[1]), abs(p[2] - bg[2])) > tol:
                mp[x, y] = 255
    return mask.getbbox()


def duration(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", p]).decode())


with tempfile.TemporaryDirectory() as tmp:
    rows = []
    for r, spec in enumerate(specs):
        label, path = spec.split("=", 1)
        d = duration(path)
        frames = []
        for i in range(n):
            dst = f"{tmp}/{r}_{i}.png"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{d * i / n:.3f}", "-i", path,
                            "-frames:v", "1", dst], check=True)
            frames.append(Image.open(dst).convert("RGB"))
        boxes = [b for b in (person_box(im) for im in frames) if b]
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        m = int(0.08 * max(x1 - x0, y1 - y0))
        W, H = frames[0].size
        box = (max(x0 - m, 0), max(y0 - m, 0), min(x1 + m, W), min(y1 + m, H))
        row = []
        for i, im in enumerate(frames):
            im = im.crop(box)
            im = im.resize((round(im.width * ROW_H / im.height), ROW_H), Image.LANCZOS)
            ImageDraw.Draw(im).text((6, 4), f"{label} {i}/{n}", fill=(255, 0, 0))
            row.append(im)
        rows.append(row)
    width = max(sum(im.width for im in row) for row in rows)
    sheet = Image.new("RGB", (width, ROW_H * len(rows)), "white")
    for r, row in enumerate(rows):
        x = 0
        for im in row:
            sheet.paste(im, (x, r * ROW_H))
            x += im.width
    sheet.save(out)
    print(out)
