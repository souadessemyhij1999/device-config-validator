"""Record the README's terminal demo: the real CLI output, rendered frame by frame into a GIF.

The output is produced by devcheck itself (with colours on), so the GIF shows exactly what the tool prints.

    python scripts/make_demo_gif.py
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from devcheck import Validator  # noqa: E402
from devcheck.reporters import render  # noqa: E402

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SIZE, LINE_H, PAD, TOP = 15, 22, 22, 46
COLS, ROWS = 112, 25
BG, FG, DIM = (13, 17, 23), (220, 225, 232), (125, 133, 144)
ANSI_FG = {30: (13, 17, 23), 31: (255, 107, 107), 32: (87, 211, 140), 33: (240, 190, 70), 36: (100, 200, 230),
           97: (255, 255, 255)}
ANSI_BG = {41: (210, 60, 60), 42: (60, 175, 105), 43: (225, 170, 40)}
PROMPT = (87, 211, 140)

font = ImageFont.truetype(FONT, SIZE)
bold = ImageFont.truetype(FONT_BOLD, SIZE)
CW = font.getlength("M")
W = int(PAD * 2 + CW * COLS)
H = TOP + PAD + LINE_H * ROWS


def spans(line: str):
    """Split a line with ANSI colour codes into (text, fg, bg, bold) pieces."""
    fg, bg, b = FG, None, False
    pos = 0
    for m in re.finditer(r"\x1b\[([\d;]*)m", line):
        if m.start() > pos:
            yield line[pos:m.start()], fg, bg, b
        for code in [int(c) for c in m.group(1).split(";") if c] or [0]:
            if code == 0:
                fg, bg, b = FG, None, False
            elif code == 1:
                b = True
            elif code == 2:
                fg = DIM
            elif code in ANSI_FG:
                fg = ANSI_FG[code]
            elif code in ANSI_BG:
                bg = ANSI_BG[code]
        pos = m.end()
    if pos < len(line):
        yield line[pos:], fg, bg, b


def frame(lines: list[str], cursor: bool = False) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 34], fill=(30, 36, 44))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([16 + i * 22, 11, 28 + i * 22, 23], fill=c)
    d.text((W / 2, 17), "devcheck: appliance configuration validator", font=font, fill=DIM, anchor="mm")
    visible = lines[-ROWS:]
    for row, line in enumerate(visible):
        x, y = PAD, TOP + row * LINE_H
        col = 0
        for text, fg, bg, b in spans(line):
            text = text[:max(COLS - col, 0)]
            if not text:
                continue
            w = CW * len(text)
            if bg:
                d.rectangle([x, y - 2, x + w, y + LINE_H - 5], fill=bg)
            d.text((x, y), text, font=bold if b else font, fill=fg)
            x += w
            col += len(text)
        if cursor and row == len(visible) - 1:
            d.rectangle([x + 2, y, x + CW, y + SIZE + 2], fill=FG)
    return img


def typed(prefix: list[str], command: str):
    """Frames of a command being typed at the prompt."""
    for k in range(0, len(command) + 1, 3):
        yield frame(prefix + [f"\x1b[32;1m$\x1b[0m {command[:k]}"], cursor=True), 45
    yield frame(prefix + [f"\x1b[32;1m$\x1b[0m {command}"], cursor=True), 350


def scrolled(prefix: list[str], output: list[str], step: int = 2):
    for k in range(step, len(output) + step, step):
        yield frame(prefix + output[:k]), 70


def main():
    validator = Validator()
    files = ["samples/valid", "samples/invalid/dw_typos.json", "samples/invalid/oven_out_of_range.json"]
    reports = validator.validate_paths([ROOT / f for f in files])
    for r in reports:
        r.source = str(Path(r.source).relative_to(ROOT))
    out1 = render(reports, "text", color=True).rstrip("\n").splitlines()
    cmd1 = "devcheck validate " + " ".join(files)
    out2 = subprocess.run([sys.executable, "-m", "devcheck", "explain", "E303"], capture_output=True, text=True,
                          cwd=ROOT).stdout.rstrip("\n").splitlines()
    wrapped = []
    for line in out2:                                   # wrap the explanation to the terminal width
        while len(line) > COLS - 2:
            cut = line.rfind(" ", 0, COLS - 2)
            wrapped.append(line[:cut])
            line = line[cut + 1:]
        wrapped.append(line)
    cmd2 = "devcheck explain E303"

    frames: list[tuple[Image.Image, int]] = []
    frames += list(typed([], cmd1))
    screen1 = [f"\x1b[32;1m$\x1b[0m {cmd1}"]
    frames += list(scrolled(screen1, out1))
    frames.append((frame(screen1 + out1), 3200))
    screen2 = screen1 + out1 + [""]
    frames += list(typed(screen2, cmd2))
    screen2 = screen2 + [f"\x1b[32;1m$\x1b[0m {cmd2}"]
    frames += list(scrolled(screen2, wrapped, step=1))
    frames.append((frame(screen2 + wrapped + ["", "\x1b[32;1m$\x1b[0m "], cursor=True), 3600))

    # one shared palette keeps colours stable from frame to frame and the file small
    sample = [frames[i][0] for i in range(0, len(frames), max(len(frames) // 6, 1))] + [frames[-1][0]]
    sheet = Image.new("RGB", (W, H * len(sample)))
    for i, im in enumerate(sample):
        sheet.paste(im, (0, H * i))
    palette_src = sheet.quantize(colors=96, method=Image.Quantize.MEDIANCUT)
    images = [f.quantize(palette=palette_src, dither=Image.Dither.NONE) for f, _ in frames]
    out = ROOT / "assets" / "demo.gif"
    images[0].save(out, save_all=True, append_images=images[1:], duration=[d for _, d in frames], loop=0,
                   optimize=False)
    frames[len(frames) // 2][0].save(ROOT / "assets" / "demo_still.png")
    print(f"wrote {out} ({len(images)} frames, {out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
