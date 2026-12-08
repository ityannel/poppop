"""スキャン・パズルのピース用シールと、ピースの切り抜き線を作る。

puzzle/puzzle-data.json のカードごとに、
- puzzle/stickers/<ID>.png       … 400 dpi の表のシール（ピースと同じ形、絵とコード）
- puzzle/stickers/back/<ID>.png  … 裏のシール（形は左右反対、QR を大きく）
- puzzle/stickers/cut.svg   … ピースの外形（レーザーカッター用、mm 単位）
を書き出す。

ピースはジグソーの形をしている。値ピースは右に出っぱり、道具ピースは左にくぼみと右に出っぱり、
おわりピースは左にくぼみだけ。だから「値 → 道具 … → おわり」の順にしかつながらない。
出っぱりには `>>` が描いてあり、つなげると `[1, 2, 3] >> Sum >> Display.` と読める。
QR は裏に貼る。並べたあとピースを 1 つずつ裏返して読む（左からでも右からでも読める）。

見た目は popcorn.itya.site と同じ：紺の線、ドット絵のポップコーンとシンシン、
パステルの市松もようとキラキラ、黄・青・ピンク。

使い方（フォントはリポジトリに入れていないので、Google Fonts から取ってきたフォルダを渡す）:

    pip install pillow segno
    python tools/build_puzzle_stickers.py --fonts path/to/fonts

フォルダに要るもの: LINESeedJP-Bold.ttf, LINESeedJP-ExtraBold.ttf,
Silkscreen-Regular.ttf, Silkscreen-Bold.ttf, JetBrainsMono[wght].ttf（名前に JetBrainsMono を含めば可）
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from pathlib import Path

import segno
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "puzzle" / "puzzle-data.json"
OUT = ROOT / "puzzle" / "stickers"
IMG = ROOT / "lp" / "img"

DPI = 400
MM = DPI / 25.4

# ピースの寸法（mm）
BODY_W = 64.0
BODY_H = 84.0
RADIUS = 3.5
JOINT_Y = 28.0  # 出っぱりの中心の高さ（コードの行と同じ高さ）
NECK_W = 8.0
NECK_LEN = 3.0
HEAD_R = 6.5
TAB = NECK_LEN + HEAD_R * 2 - 1.0  # 本体から外に出る長さ（頭の円を少しネックにかぶせる）
GAP = 0.25  # くぼみ側の遊び（切るとき用）
CANVAS_W = BODY_W + TAB
BORDER = 1.1

INK = (19, 32, 74)
CREAM = (255, 246, 227)
WHITE = (255, 255, 255)
YELLOW = (255, 210, 63)
BLUE = (37, 99, 255)
PINK = (255, 79, 139)
KIND = {
    "value": {"color": YELLOW, "text": INK, "en": "VALUE", "ja": "値", "soft": (255, 244, 204)},
    "tool": {"color": BLUE, "text": WHITE, "en": "TOOL", "ja": "道具", "soft": (226, 235, 255)},
    "end": {"color": PINK, "text": WHITE, "en": "OUTPUT", "ja": "おわり", "soft": (255, 226, 237)},
}
SYNTAX = {
    "pipe": (227, 38, 106),
    "fn": (29, 79, 216),
    "str": (10, 132, 88),
    "num": (180, 82, 10),
    "at": (208, 96, 10),
    "op": (86, 96, 138),
    "plain": INK,
}


def px(mm: float) -> int:
    return int(round(mm * MM))


# ---------- 形 ----------
def has_socket(kind: str) -> bool:
    return kind in ("tool", "end")


def has_tab(kind: str) -> bool:
    return kind in ("value", "tool")


def piece_mask(kind: str, inset_mm: float = 0.0, scale: int = 1) -> Image.Image:
    """ピースの形（白=中）。inset_mm だけ内側に縮めた形も作れる。"""
    s = MM * scale
    w, h = int(CANVAS_W * s), int(BODY_H * s)
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    i = inset_mm * s
    d.rounded_rectangle([i, i, BODY_W * s - i, BODY_H * s - i], radius=max(1, (RADIUS - inset_mm) * s), fill=255)
    cy = JOINT_Y * s
    if has_tab(kind):
        x0 = BODY_W * s - i - 1
        d.rectangle([x0, cy - (NECK_W / 2 - inset_mm) * s, (BODY_W + NECK_LEN + 1) * s, cy + (NECK_W / 2 - inset_mm) * s], fill=255)
        hx = (BODY_W + NECK_LEN + HEAD_R - 1.0) * s
        r = (HEAD_R - inset_mm) * s
        d.ellipse([hx - r, cy - r, hx + r, cy + r], fill=255)
    if has_socket(kind):
        g = GAP
        d.rectangle([-1, cy - (NECK_W / 2 + g + inset_mm) * s, (NECK_LEN + 1) * s, cy + (NECK_W / 2 + g + inset_mm) * s], fill=0)
        hx = (NECK_LEN + HEAD_R - 1.0) * s
        r = (HEAD_R + g + inset_mm) * s
        d.ellipse([hx - r, cy - r, hx + r, cy + r], fill=0)
    return mask


def smooth_mask(kind: str, inset_mm: float = 0.0) -> Image.Image:
    big = piece_mask(kind, inset_mm, scale=3)
    return big.resize((px(CANVAS_W), px(BODY_H)), Image.LANCZOS)


def cut_path(kind: str, ox: float, oy: float) -> str:
    """ピースの外形を SVG の path にする（mm）。"""
    cy = oy + JOINT_Y
    n = NECK_W / 2
    r = HEAD_R
    pts = []
    x0, y0, x1, y1 = ox, oy, ox + BODY_W, oy + BODY_H
    rr = RADIUS
    d = [f"M{x0 + rr:.2f},{y0:.2f}", f"H{x1 - rr:.2f}", f"A{rr},{rr} 0 0 1 {x1:.2f},{y0 + rr:.2f}"]
    if has_tab(kind):
        hx = x1 + NECK_LEN + HEAD_R - 1.0
        dy = math.sqrt(max(r * r - (hx - (x1 + NECK_LEN)) ** 2, 0))
        d += [f"V{cy - n:.2f}", f"H{x1 + NECK_LEN:.2f}"]
        # ネックの上端から頭の円をぐるっと回ってネックの下端へ
        ya = cy - n
        xa = hx - math.sqrt(max(r * r - n * n, 0))
        d += [f"L{xa:.2f},{ya:.2f}", f"A{r},{r} 0 1 1 {xa:.2f},{cy + n:.2f}", f"H{x1:.2f}"]
        del dy
    d += [f"V{y1 - rr:.2f}", f"A{rr},{rr} 0 0 1 {x1 - rr:.2f},{y1:.2f}", f"H{x0 + rr:.2f}", f"A{rr},{rr} 0 0 1 {x0:.2f},{y1 - rr:.2f}"]
    if has_socket(kind):
        g = GAP
        nn = n + g
        rg = r + g
        hx = x0 + NECK_LEN + HEAD_R - 1.0
        xa = hx - math.sqrt(max(rg * rg - nn * nn, 0))
        d += [f"V{cy + nn:.2f}", f"H{xa:.2f}", f"A{rg},{rg} 0 1 0 {xa:.2f},{cy - nn:.2f}", f"H{x0:.2f}"]
    d += [f"V{y0 + rr:.2f}", f"A{rr},{rr} 0 0 1 {x0 + rr:.2f},{y0:.2f}", "Z"]
    del pts
    return " ".join(d)


# ---------- 素材 ----------
class Fonts:
    def __init__(self, folder: Path):
        def find(pattern: str) -> Path:
            hits = sorted(p for p in folder.iterdir() if re.search(pattern, p.name))
            if not hits:
                raise SystemExit(f"{folder} に {pattern} のフォントがありません")
            return hits[0]

        self.jp_bold = find(r"LINESeedJP-Bold")
        self.jp_heavy = find(r"LINESeedJP-ExtraBold")
        self.pixel = find(r"Silkscreen-Regular")
        self.pixel_bold = find(r"Silkscreen-Bold")
        self.mono = find(r"JetBrainsMono")

    def get(self, which: str, size_mm: float) -> ImageFont.FreeTypeFont:
        font = ImageFont.truetype(str(getattr(self, which)), max(8, px(size_mm)))
        if which == "mono":
            try:
                font.set_variation_by_axes([800])
            except (OSError, ValueError):
                pass
        return font


def sprite(path: Path, height_mm: float) -> Image.Image:
    im = Image.open(path).convert("RGBA")
    k = max(1, round(px(height_mm) / im.height))
    return im.resize((im.width * k, im.height * k), Image.NEAREST)


def tokens(code: str):
    pattern = re.compile(r'(?P<str>"[^"]*")|(?P<num>\d+(?:\.\d+)?)|(?P<pipe>>>)|(?P<at>@)|(?P<fn>[A-Z][A-Za-z]*)|(?P<op>[%=*+\-/<>!]+|[()\[\],.])|(?P<sp>\s+)')
    for m in pattern.finditer(code):
        kind = m.lastgroup
        yield m.group(), ("plain" if kind == "sp" else kind)


# ---------- 背景 ----------
def background(w: int, h: int, seed: int) -> Image.Image:
    left, right = (214, 232, 255), (255, 222, 232)
    bg = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(bg)
    cell = px(4)
    for gx in range(0, w, cell):
        t = gx / max(1, w)
        base = tuple(int(left[i] + (right[i] - left[i]) * t) for i in range(3))
        light = tuple(min(255, c + 12) for c in base)
        for gy in range(0, h, cell):
            d.rectangle([gx, gy, gx + cell, gy + cell], fill=light if (gx // cell + gy // cell) % 2 else base)
    dot = max(2, px(0.35))
    for gx in range(cell // 2, w, cell * 2):
        for gy in range(cell // 2, h, cell * 2):
            d.rectangle([gx, gy, gx + dot, gy + dot], fill=(255, 255, 255))
    rnd = random.Random(seed)
    for _ in range(5):
        x, y, r = rnd.randrange(w), rnd.randrange(h), px(rnd.uniform(2.0, 4.5))
        d.ellipse([x - r, y - r, x + r, y + r], outline=(170, 200, 255), width=max(2, px(0.35)))
    for _ in range(9):
        x, y = rnd.randrange(w), rnd.randrange(h)
        star(d, x, y, px(rnd.uniform(0.9, 1.8)), rnd.choice([(255, 196, 61), (255, 111, 160), (160, 130, 255), (110, 170, 255)]))
    return bg


def star(d: ImageDraw.ImageDraw, x: int, y: int, r: int, color) -> None:
    k = r * 0.28
    d.polygon([(x, y - r), (x + k, y - k), (x + r, y), (x + k, y + k), (x, y + r), (x - k, y + k), (x - r, y), (x - k, y - k)], fill=color)


# ---------- 1 枚 ----------
def fit_font(fonts: Fonts, which: str, text: str, max_w: int, start_mm: float, min_mm: float) -> ImageFont.FreeTypeFont:
    size = start_mm
    while size > min_mm:
        f = fonts.get(which, size)
        if f.getlength(text) <= max_w:
            return f
        size -= 0.2
    return fonts.get(which, min_mm)


def shadow_panel(img: Image.Image, box, radius_mm: float, fill=WHITE, offset_mm: float = 0.9, line_mm: float = 0.55) -> None:
    d = ImageDraw.Draw(img)
    o = px(offset_mm)
    x0, y0, x1, y1 = box
    d.rounded_rectangle([x0 + o, y0 + o, x1 + o, y1 + o], radius=px(radius_mm), fill=INK)
    d.rounded_rectangle(box, radius=px(radius_mm), fill=fill, outline=INK, width=px(line_mm))


def picture(art: Image.Image, kind: str, box, index: int) -> None:
    """表の絵の窓。値＝弾ける前の粒、道具＝粒がはじける、おわり＝シンシンとポップコーン"""
    d = ImageDraw.Draw(art)
    cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    if kind == "value":
        for i, (dx, dy, hmm) in enumerate([(-5.5, 2.5, 9.0), (5.5, 3.0, 8.0), (0, -5.0, 10.0)]):
            sp = sprite(IMG / "kernel" / f"kernel-{(index * 3 + i) % 15 + 1:02d}.webp", hmm)
            art.alpha_composite(sp, (cx + px(dx) - sp.width // 2, cy + px(dy) - sp.height // 2))
    elif kind == "tool":
        sp = sprite(IMG / "kernel" / f"kernel-{index % 15 + 1:02d}.webp", 8.0)
        art.alpha_composite(sp, (cx - px(7.5) - sp.width // 2, cy - sp.height // 2))
        sp = sprite(IMG / "pop" / f"pop-{index % 15 + 1:02d}.webp", 11.0)
        art.alpha_composite(sp, (cx + px(6.5) - sp.width // 2, cy - sp.height // 2))
        # ドットの矢印
        u = px(0.8)
        ax = cx - px(1.6)
        for k in range(3):
            d.rectangle([ax + k * u, cy - u // 2, ax + k * u + u - 1, cy + u // 2], fill=INK)
        for k in range(3):
            d.rectangle([ax + 2 * u - k * u, cy - u // 2 - (k + 1) * u, ax + 3 * u - k * u - 1, cy - u // 2 - k * u - 1], fill=INK)
            d.rectangle([ax + 2 * u - k * u, cy + u // 2 + k * u + 1, ax + 3 * u - k * u - 1, cy + u // 2 + (k + 1) * u], fill=INK)
        star(d, cx + px(10.5), cy - px(8), px(1.3), (255, 196, 61))
        star(d, cx - px(9.5), cy + px(8), px(1.0), (255, 120, 170))
    else:
        xin = Image.open(IMG / "xinxin-poses.png").convert("RGBA")
        pose = xin.crop((36 * 2, 0, 36 * 3, xin.height))
        k = max(1, round(px(22) / pose.height))
        pose = pose.resize((pose.width * k, pose.height * k), Image.NEAREST)
        art.alpha_composite(pose, (cx - pose.width // 2, box[3] - px(1.5) - pose.height))
        for i, (dx, dy) in enumerate([(-9, -7), (9.5, -4), (-8, 6)]):
            sp = sprite(IMG / "pop" / f"pop-{(index + i * 5) % 15 + 1:02d}.webp", 5.0)
            art.alpha_composite(sp, (cx + px(dx) - sp.width // 2, cy + px(dy) - sp.height // 2))


def back_sticker(card: dict, fonts: Fonts, prefix: str, index: int) -> Image.Image:
    """裏のシール。ピースを裏返すと形が左右反対になるので、表の形を鏡にしたものに QR を大きく描く。"""
    kind = card["kind"]
    look = KIND[kind]
    w, h = px(CANVAS_W), px(BODY_H)
    outer = ImageOps.mirror(smooth_mask(kind))
    inner = ImageOps.mirror(smooth_mask(kind, BORDER))
    bx0, bx1 = px(TAB), px(CANVAS_W)  # 裏では本体が右に寄る

    art = Image.new("RGBA", (w, h), look["soft"] + (255,))
    d = ImageDraw.Draw(art)
    # うすい市松
    cell = px(4)
    for yy in range(0, h, cell):
        for xx in range(0, w, cell):
            if (xx // cell + yy // cell) % 2:
                d.rectangle([xx, yy, xx + cell - 1, yy + cell - 1], fill=tuple(max(0, c - 10) for c in look["soft"]))

    # 帯
    band_h = px(10.5)
    d.rectangle([bx0, 0, bx1, band_h], fill=look["color"])
    d.rectangle([bx0, band_h, bx1, band_h + px(0.6)], fill=INK)
    en = fonts.get("pixel_bold", 3.2)
    d.text((bx0 + px(4), px(5.4)), f"{look['en']}  #{card['id']}", font=en, fill=look["text"], anchor="lm")
    back = fonts.get("pixel_bold", 2.6)
    d.text((bx1 - px(4), px(5.4)), "BACK", font=back, fill=look["text"], anchor="rm")

    # コードを小さく（係の人が見分けるため）
    code = card["code"]
    socket_room = px(NECK_LEN + HEAD_R * 2 + 1.5) if has_socket(kind) else px(4)
    tl, tr = bx0 + px(4), bx1 - socket_room
    mono = fit_font(fonts, "mono", code, tr - tl, 4.6, 2.6)
    d.text(((tl + tr) / 2, px(JOINT_Y - 4.5)), code, font=mono, fill=INK, anchor="mm")
    lab = fit_font(fonts, "jp_bold", card["label"], tr - tl, 3.0, 2.2)
    d.text(((tl + tr) / 2, px(JOINT_Y + 1.5)), card["label"], font=lab, fill=INK, anchor="mm")

    # 大きな QR
    qr_mm = 44.0
    qx0 = (bx0 + bx1) // 2 - px(qr_mm) // 2
    qy0 = px(BODY_H - 5.0 - qr_mm)
    box = [qx0, qy0, qx0 + px(qr_mm), qy0 + px(qr_mm)]
    shadow_panel(art, box, 2.0)
    qr = segno.make(prefix + card["id"], error="h", micro=False)
    mods = qr.symbol_size(border=0)[0]
    scale = max(1, px(qr_mm - 10.0) // mods)  # まわりに 4 マス分ほどの白
    qr_img = Image.new("RGBA", (mods * scale, mods * scale), WHITE + (255,))
    qd = ImageDraw.Draw(qr_img)
    for y, row in enumerate(qr.matrix):
        for x, bit in enumerate(row):
            if bit:
                qd.rectangle([x * scale, y * scale, x * scale + scale - 1, y * scale + scale - 1], fill=INK)
    art.alpha_composite(qr_img, (box[0] + (box[2] - box[0] - qr_img.width) // 2, box[1] + (box[3] - box[1] - qr_img.height) // 2))

    # 出っぱり（裏では左）
    if has_tab(kind):
        hx = px(TAB) - px(NECK_LEN + HEAD_R - 1.0)
        cy = px(JOINT_Y)
        r = px(HEAD_R)
        d.rectangle([hx, cy - px(NECK_W / 2), px(TAB + BORDER + 0.1), cy + px(NECK_W / 2)], fill=INK)
        d.ellipse([hx - r, cy - r, hx + r, cy + r], fill=INK)

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(Image.new("RGBA", (w, h), INK + (255,)), (0, 0), outer)
    out.paste(art, (0, 0), inner)
    return out


def sticker(card: dict, fonts: Fonts, prefix: str, index: int) -> Image.Image:
    kind = card["kind"]
    look = KIND[kind]
    w, h = px(CANVAS_W), px(BODY_H)
    outer = smooth_mask(kind)
    inner = smooth_mask(kind, BORDER)

    art = background(w, h, seed=index * 7 + 3).convert("RGBA")
    d = ImageDraw.Draw(art)

    left = px(NECK_LEN + HEAD_R * 2 + 1.5) if has_socket(kind) else px(4)
    right = px(BODY_W - 4)

    # 見出しの帯
    band_h = px(12.5)
    d.rectangle([0, 0, px(BODY_W), band_h], fill=look["color"])
    d.rectangle([0, band_h, px(BODY_W), band_h + px(0.6)], fill=INK)
    en = fonts.get("pixel_bold", 3.6)
    ja = fonts.get("jp_heavy", 4.2)
    x = px(4)
    by = px(3.4)
    d.text((x, by), look["en"], font=en, fill=look["text"])
    d.text((x + en.getlength(look["en"]) + px(1.6), by - px(0.5)), look["ja"], font=ja, fill=look["text"])
    idf = fonts.get("pixel_bold", 3.2)
    idt = f"#{card['id']}"
    chip_w = idf.getlength(idt) + px(2.4)
    cx1 = px(BODY_W - 3.6)
    d.rounded_rectangle([cx1 - chip_w, px(2.6), cx1, px(8.9)], radius=px(1.2), fill=WHITE, outline=INK, width=px(0.45))
    d.text((cx1 - chip_w + px(1.2), px(3.5)), idt, font=idf, fill=INK)

    # コードの窓（出っぱりの高さにそろえる）
    code = card["code"]
    shown = code[3:] if code.startswith(">> ") else code
    panel = [left, px(JOINT_Y - 8.5), right, px(JOINT_Y + 8.5)]
    shadow_panel(art, panel, 2.0)
    # 窓のタイトルバー（サイトのウィンドウ風）
    bar_h = px(3.4)
    d.rounded_rectangle([panel[0], panel[1], panel[2], panel[1] + bar_h + px(1.5)], radius=px(2.0), fill=(232, 238, 255), outline=INK, width=px(0.55))
    d.rectangle([panel[0] + px(0.55), panel[1] + bar_h, panel[2] - px(0.55), panel[1] + bar_h + px(1.4)], fill=WHITE)
    d.line([panel[0], panel[1] + bar_h, panel[2], panel[1] + bar_h], fill=INK, width=px(0.45))
    for k, c in enumerate([(255, 95, 87), (255, 189, 46), (40, 200, 64)]):
        r = px(0.75)
        cx = panel[0] + px(2.2) + k * px(2.3)
        cy = panel[1] + bar_h // 2
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c, outline=INK, width=max(1, px(0.2)))
    fname = fonts.get("pixel", 2.1)
    d.text((panel[0] + px(9.2), panel[1] + px(0.55)), f"{card['id'].lower()}.pop", font=fname, fill=INK)

    max_w = panel[2] - panel[0] - px(4)
    mono = fit_font(fonts, "mono", shown, max_w, 7.6, 3.2)
    total = mono.getlength(shown)
    tx = (panel[0] + panel[2]) / 2 - total / 2
    ty = (panel[1] + bar_h + panel[3]) / 2
    for text, k in tokens(shown):
        d.text((tx, ty), text, font=mono, fill=SYNTAX[k], anchor="lm")
        tx += mono.getlength(text)

    # ことば
    lab = fit_font(fonts, "jp_heavy", card["label"], right - left, 4.0, 2.6)
    d.text(((left + right) / 2, px(JOINT_Y + 12.6)), card["label"], font=lab, fill=INK, anchor="mm")

    # 絵の窓（QR は裏のシールにある）
    qr_mm = 27.0
    qx0 = px(BODY_W / 2 + (NECK_LEN + HEAD_R) / 2 - qr_mm / 2) if has_socket(kind) else px(BODY_W / 2 - qr_mm / 2)
    qy0 = px(JOINT_Y + 17.0)
    box = [qx0, qy0, qx0 + px(qr_mm), qy0 + px(qr_mm)]
    shadow_panel(art, box, 1.6, fill=look["soft"])
    picture(art, kind, box, index)
    hint = fonts.get("pixel", 1.9)
    d.text(((box[0] + box[2]) / 2, box[3] + px(2.6)), "QR IS ON THE BACK", font=hint, fill=INK, anchor="mm")

    # ドット絵（値＝弾ける前の粒、道具＝はじけかけ、おわり＝ポップコーンとシンシン）
    rnd = random.Random(index)
    side_l = (left + box[0]) // 2
    side_r = (box[2] + px(BODY_W)) // 2
    if kind == "value":
        for i, (sx, sy) in enumerate([(side_l, box[1] + px(6)), (side_r, box[1] + px(15)), (side_l + px(1), box[1] + px(21))]):
            sp = sprite(IMG / "kernel" / f"kernel-{(index * 3 + i) % 15 + 1:02d}.webp", 5.2)
            art.alpha_composite(sp, (sx - sp.width // 2, sy - sp.height // 2))
    elif kind == "tool":
        sp = sprite(IMG / "kernel" / f"kernel-{index % 15 + 1:02d}.webp", 4.8)
        art.alpha_composite(sp, (side_r - sp.width // 2, box[1] + px(5)))
        sp = sprite(IMG / "pop" / f"pop-{index % 15 + 1:02d}.webp", 6.0)
        art.alpha_composite(sp, (side_r - sp.width // 2, box[1] + px(17)))
        star(d, side_r + px(3.2), box[1] + px(12), px(1.3), (255, 196, 61))
    else:
        for i, (sx, sy) in enumerate([(px(5.5), box[3] - px(2)), (px(BODY_W - 3), box[1] - px(1)), (side_r, box[1] + px(16))]):
            sp = sprite(IMG / "pop" / f"pop-{(index + i * 5) % 15 + 1:02d}.webp", 5.0)
            art.alpha_composite(sp, (sx - sp.width // 2, sy - sp.height // 2))

    # フッター
    foot = fonts.get("pixel", 1.9)
    d.text((px(BODY_W / 2), px(BODY_H - 2.6)), "POPCORN.ITYA.SITE", font=foot, fill=INK, anchor="mm")

    # 出っぱり（ここが >> になる）
    if has_tab(kind):
        hx = px(BODY_W + NECK_LEN + HEAD_R - 1.0)
        cy = px(JOINT_Y)
        r = px(HEAD_R)
        d.rectangle([px(BODY_W - BORDER - 0.1), cy - px(NECK_W / 2), hx, cy + px(NECK_W / 2)], fill=INK)
        d.ellipse([hx - r, cy - r, hx + r, cy + r], fill=INK)
        pf = fonts.get("pixel_bold", 5.2)
        d.text((hx + px(0.3), cy - px(0.2)), ">>", font=pf, fill=YELLOW, anchor="mm")

    # 形で切り抜き、紺のふちをつける
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ink_layer = Image.new("RGBA", (w, h), INK + (255,))
    out.paste(ink_layer, (0, 0), outer)
    out.paste(art, (0, 0), inner)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fonts", type=Path, required=True, help="フォントの入ったフォルダ")
    parser.add_argument("--only", help="この番号のカードだけ作る（例: T3）")
    args = parser.parse_args()

    data = json.loads(DATA.read_text(encoding="utf-8"))
    fonts = Fonts(args.fonts)
    OUT.mkdir(parents=True, exist_ok=True)
    for i, card in enumerate(data["cards"]):
        if args.only and card["id"] != args.only:
            continue
        im = sticker(card, fonts, data["qrPrefix"], i)
        im.save(OUT / f"{card['id']}.png", dpi=(DPI, DPI), optimize=True)
        back = back_sticker(card, fonts, data["qrPrefix"], i)
        (OUT / "back").mkdir(exist_ok=True)
        back.save(OUT / "back" / f"{card['id']}.png", dpi=(DPI, DPI), optimize=True)
        print("wrote", card["id"])

    # レーザーカッター用の外形（A3 横に並べる）
    cols, pitch_x, pitch_y, margin = 4, CANVAS_W + 6, BODY_H + 6, 10
    paths = []
    for i, card in enumerate(data["cards"]):
        ox = margin + (i % cols) * pitch_x
        oy = margin + (i // cols) * pitch_y
        paths.append(f'  <path id="{card["id"]}" d="{cut_path(card["kind"], ox, oy)}"/>')
    rows = math.ceil(len(data["cards"]) / cols)
    sw, sh = margin * 2 + cols * pitch_x, margin * 2 + rows * pitch_y
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{sw:.0f}mm" height="{sh:.0f}mm" viewBox="0 0 {sw:.0f} {sh:.0f}">\n'
        '  <!-- スキャン・パズルのピースの外形。赤い線で切る。tools/build_puzzle_stickers.py が作る -->\n'
        '  <g fill="none" stroke="#ff0000" stroke-width="0.1">\n' + "\n".join(paths) + "\n  </g>\n</svg>\n"
    )
    (OUT / "cut.svg").write_text(svg, encoding="utf-8")
    print("wrote cut.svg")


if __name__ == "__main__":
    main()
