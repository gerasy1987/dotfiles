#!/usr/bin/env python3
"""Render an image into fastfetch-ready text art (logo type "file-raw").

Usage: render-logo.py IMAGE OUT.txt [--style ascii|ascii-mono|blocks] [--cols 40] [--lines 20]
                      [--crop GEOMETRY] [--gamma 0.6] [--ramp " .:-=+*#%@"]
Needs ImageMagick's `magick` on PATH. Terminal cells are roughly twice as tall as wide, so a square
image looks square at cols = 2 * lines. "ascii" picks a ramp character by brightness and colors it
with the pixel's own color; "ascii-mono" is plain characters; "blocks" paints true-color half-blocks.
Example (GitHub avatar): curl -L https://github.com/<user>.png -o me.png && render-logo.py me.png avatar.txt
"""
import argparse, subprocess, pathlib

RESET = "\x1b[0m"
ap = argparse.ArgumentParser()
ap.add_argument("image"); ap.add_argument("out", type=pathlib.Path)
ap.add_argument("--style", choices=["ascii", "ascii-mono", "blocks"], default="ascii")
ap.add_argument("--cols", type=int, default=40); ap.add_argument("--lines", type=int, default=20)
ap.add_argument("--crop", default="", help="optional ImageMagick geometry, centered, e.g. 56%%x92%%+0+0")
ap.add_argument("--gamma", type=float, default=0.6, help="<1 brightens mid-tones before picking a ramp char")
ap.add_argument("--ramp", default=" .:-=+*#%@", help="characters from darkest to brightest")
a = ap.parse_args()

def pixels(w, h):
    cmd = ["magick", a.image, "-background", "black", "-flatten"]
    if a.crop: cmd += ["-gravity", "center", "-crop", a.crop, "+repage"]
    cmd += ["-resize", f"{w}x{h}!", "-depth", "8", "rgb:-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return [[tuple(raw[(y*w+x)*3:(y*w+x)*3+3]) for x in range(w)] for y in range(h)]

lum = lambda p: (0.299*p[0] + 0.587*p[1] + 0.114*p[2]) / 255
fg = lambda p: f"\x1b[38;2;{p[0]};{p[1]};{p[2]}m"
bg = lambda p: f"\x1b[48;2;{p[0]};{p[1]};{p[2]}m"

def ascii_art(colored):
    px, lines = pixels(a.cols, a.lines), []
    for row in px:
        out, active = "", False
        for p in row:
            ch = a.ramp[min(int(lum(p) ** a.gamma * len(a.ramp)), len(a.ramp) - 1)]
            if ch == " " or not colored:
                out += (RESET if active else "") + ch; active = False
            else:
                boost = tuple(min(255, int(v * 1.25) + 25) for v in p)  # keep dim chars readable on a dark terminal
                out += fg(boost) + ch; active = True
        lines.append(out.rstrip() if not colored else out + (RESET if active else ""))
    return lines

def blocks():
    px = pixels(a.cols, a.lines*2)
    return ["".join(fg(px[y][x]) + bg(px[y+1][x]) + "▀" for x in range(a.cols)) + RESET for y in range(0, a.lines*2, 2)]

lines = blocks() if a.style == "blocks" else ascii_art(colored=(a.style == "ascii"))
if a.style == "ascii-mono": lines = [l.ljust(a.cols) for l in lines]   # equal widths keep fastfetch's columns aligned
a.out.write_text("\n".join(lines) + "\n")
print(f"wrote {a.out} ({a.cols}x{a.lines}, {a.style})")
