"""Rows of frames at equal loop fractions, one row per clip, aspect ratio kept.

    python compare_rows.py OUT.png N "label=clip.mp4" ["label=clip.mp4" ...]
"""
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

out, n, specs = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
ROW_H = 320


def duration(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", p]).decode())


with tempfile.TemporaryDirectory() as tmp:
    rows = []
    for r, spec in enumerate(specs):
        label, path = spec.split("=", 1)
        d = duration(path)
        row = []
        for i in range(n):
            dst = f"{tmp}/{r}_{i}.png"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{d * i / n:.3f}", "-i", path,
                            "-frames:v", "1", "-vf", f"scale=-2:{ROW_H}", dst], check=True)
            im = Image.open(dst).convert("RGB")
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
