"""刷ってしまった古いピースを、透明な台の上に組んだ 3D の絵にする。

    python tools/render_legacy_3d.py --fonts path/to/fonts --out out.png [--puzzle L-small2]
左: 斜め上から。右: 台の下（スマホ側）から見上げたところ（裏の QR シール）。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely import affinity

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_puzzle_3d as b  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BODY = {"tool": (246, 246, 242), "value": (92, 186, 120), "end": (255, 79, 139)}
TEXT = {"tool": (60, 70, 110), "value": (255, 255, 255), "end": (255, 255, 255)}
BG = (255, 246, 227)
INK = (19, 32, 74)


def build_scene(cards, font):
    """(三角形 (3x3), 色) のリスト。ピース k は x = k*W に置く（出っぱりが次のくぼみに入る）"""
    scene = []
    for k, card in enumerate(cards):
        for geom, z0, z1, role in b.legacy_parts(card, font):
            if role == "qr":
                continue
            col = TEXT[card["kind"]] if role == "text" else BODY[card["kind"]]
            for t in b.extrude(affinity.translate(geom, k * b.W, 0), z0, z1):
                scene.append((np.array(t, float), col, role, card["kind"]))
    return scene


def camera(az, el):
    a, e = math.radians(az), math.radians(el)
    # ワールド (x 右, y 奥, z 上) → 画面
    right = np.array([math.cos(a), math.sin(a), 0])
    fwd = np.array([-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), -math.sin(e)])  # 見る向き
    up = np.cross(right, fwd)
    return right, up, fwd


def render(tris, view, size, quads=(), az=0, el=35, scale=7.0, up_view=False, quads_last=False):
    """tris: 不透明の三角形。quads: 半透明の板 (4点, 色, alpha)。奥から順に描く。"""
    right, up, fwd = camera(az, el)
    if up_view:  # 下から見上げる
        up = -up
        fwd = -fwd
    light = np.array([-0.4, -0.6, 0.7]); light /= np.linalg.norm(light)
    W, H = size
    img = Image.new("RGB", size, BG)
    d = ImageDraw.Draw(img, "RGBA")
    allpts = np.concatenate([t[0].reshape(-1, 3) for t in tris] + [np.array(q[0]) for q in quads])
    ctr = (allpts.min(0) + allpts.max(0)) / 2

    def proj(p):
        v = p - ctr
        return np.array([W / 2 + (v @ right) * scale, H / 2 - (v @ up) * scale]), v @ fwd

    items = []
    for t, col, role, kind in tris:
        n = np.cross(t[1] - t[0], t[2] - t[0])
        ln = np.linalg.norm(n)
        if ln < 1e-9:
            continue
        n /= ln
        if n @ fwd > 0:  # 裏向きは見えない（閉じた立体）
            continue
        sh = 0.55 + 0.45 * max(0.0, float(n @ light))
        pts = [proj(p) for p in t]
        depth = sum(p[1] for p in pts) / 3 - (1.5 if role == "text" else 0)
        c = tuple(int(min(255, v * sh)) for v in col)
        items.append((depth, [tuple(p[0]) for p in pts], c + (255,), role))
    for quad, col, alpha in quads:
        pts = [proj(np.array(p, float)) for p in quad]
        items.append((sum(p[1] for p in pts) / 4, [tuple(p[0]) for p in pts], col + (alpha,), "quad"))
    items.sort(key=lambda it: -it[0])  # 遠い順
    qs = [i for i in items if i[3] == "quad"]
    items = [i for i in items if i[3] != "quad"]
    items = items + qs if quads_last else qs + items
    for depth, poly, col, role in items:
        d.polygon(poly, fill=col)
    return img, d, proj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonts", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--puzzle", default="L-small2")
    args = ap.parse_args()
    font = args.fonts / "DotGothic16-Regular.ttf"
    kit = json.loads((ROOT / "puzzle/kit3d/kit.json").read_text())
    by = {c["id"]: c for c in kit["cards"]}
    pz = next(p for p in kit["legacyPuzzles"] if p["id"] == args.puzzle)
    cards = [by[i] for i in pz["answer"]]
    scene = build_scene(cards, font)
    n = len(cards)
    x0, x1 = -14, n * b.W + 14
    y0, y1 = -16, b.D + 16
    stand = [((x0, y0, -4), (x1, y0, -4), (x1, y1, -4), (x0, y1, -4)),
             ((x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0))]
    stand_top = [(stand[1], (150, 200, 255), 55)]
    stand_bot = [(stand[0], (150, 200, 255), 70)]
    # スマホ（台の 40 mm 下）
    px0, px1, py0, py1, pz_ = n * b.W / 2 - 40, n * b.W / 2 + 40, -30, b.D + 30, -40
    phone = ((px0, py0, pz_), (px1, py0, pz_), (px1, py1, pz_), (px0, py1, pz_))
    W, H1, H2 = 1500, 560, 360
    top, _, _ = render(scene, None, (W, H1), quads=[(phone, (60, 60, 70), 255)] + stand_top,
                       az=-6, el=38, scale=3.9)
    under, _, proj = render(scene, None, (W, H2), quads=stand_bot, az=0, el=90, scale=3.9, up_view=True, quads_last=True)
    d2 = ImageDraw.Draw(under, "RGBA")
    for k, card in enumerate(cards):
        sd = b.legacy_depth(card)
        cx = k * b.W + ((sd + b.W) / 2 if sd else b.W / 2)
        pts = [proj(np.array(p, float))[0] for p in [(cx - 16, 6, 0), (cx + 16, 6, 0), (cx + 16, 38, 0), (cx - 16, 38, 0)]]
        d2.polygon([tuple(p) for p in pts], fill=(255, 255, 255, 235), outline=INK)
        c = np.mean(pts, axis=0)
        for i in range(5):
            for j in range(5):
                if (i * 3 + j * 5 + k) % 3 == 0 or (i in (0, 4) and j in (0, 4)):
                    x = c[0] + (i - 2.5) * 11
                    y = c[1] + (j - 2.5) * 11
                    d2.rectangle((x, y, x + 10, y + 10), fill=INK)
    out = Image.new("RGB", (W, 110 + H1 + 50 + H2), BG)
    out.paste(top, (0, 110)); out.paste(under, (0, 110 + H1 + 50))
    dd = ImageDraw.Draw(out)
    f = ImageFont.truetype(str(font), 34); s = ImageFont.truetype(str(font), 24)
    dd.text((30, 20), f"刷った古いピースを透明な台に組んだところ（{pz['title']}）", fill=INK, font=f)
    dd.text((30, 70), "上: 斜め上から。台の下にスマホ（黒い四角）", fill=INK, font=s)
    dd.text((30, 110 + H1 + 12), "下: 台の下（スマホ側）から見上げたところ。裏の QR シールを左から順に読む", fill=INK, font=s)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.save(args.out)


if __name__ == "__main__":
    main()
