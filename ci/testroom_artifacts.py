#!/usr/bin/env python3
"""Testroom artifact refresh: collect run frames + result.json, build a contact sheet.

    testroom_artifacts.py <label> <run_dir> <evidencedir> <screenshots_dir>

Copies <run_dir>/frames/*.png and <run_dir>/result.json into <evidencedir>
and <screenshots_dir>/<label>/ (only the PNGs), then writes
<screenshots_dir>/<label>/contact-sheet-<label>.png listing the scenarios of
that run with the per-scenario ok/similarity/colours summary.
"""
import json, shutil, sys
from pathlib import Path
from PIL import Image, ImageDraw

label, run_dir, ev, shots = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
out_shots = shots / label
out_shots.mkdir(parents=True, exist_ok=True)
ev.mkdir(parents=True, exist_ok=True)
res = json.loads((run_dir / "result.json").read_text())
names = [r["scenario"] for r in res["results"]]
for r in res["results"]:
    src = run_dir / "frames" / (r["scenario"] + ".png")
    if src.exists():
        shutil.copyfile(src, ev / src.name)
        shutil.copyfile(src, out_shots / src.name)
shutil.copyfile(run_dir / "result.json", ev / "result.json")
# contact sheet: 3 columns, 480x360 tiles, caption strip under each
cols, tw, th, cap = 3, 480, 360, 22
rows = (len(names) + cols - 1) // cols
sheet = Image.new("RGB", (cols * tw, rows * (th + cap)), (18, 18, 26))
draw = ImageDraw.Draw(sheet)
by = {r["scenario"]: r for r in res["results"]}
for i, n in enumerate(names):
    x, y = (i % cols) * tw, (i // cols) * (th + cap)
    p = out_shots / (n + ".png")
    if p.exists():
        sheet.paste(Image.open(p).convert("RGB").resize((tw, th)), (x, y))
    r = by[n]
    sim = r.get("similarity", "-")
    draw.text((x + 6, y + th + 5), "%s  ok=%s  sim=%s  colours=%s" % (
        n, r.get("ok"), sim, (r.get("screenshot") or {}).get("distinct_colors", "-")),
        fill=(230, 230, 235))
sheet.save(out_shots / ("contact-sheet-%s.png" % label))
print("contact sheet", out_shots / ("contact-sheet-%s.png" % label), sheet.size)
print("result ok=%s scenarios=%d" % (res["ok"], len(names)))
