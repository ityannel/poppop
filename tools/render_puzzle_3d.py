"""3D パズルの図を作る（上から見たところ）。build_puzzle_3d.py と同じ形から描く。

    python tools/render_puzzle_3d.py --fonts path/to/fonts

- puzzle/kit3d/joints.png        … つなぎ目の形と、はまったところ
- puzzle/kit3d/plates/overview.png … プレートの並べ方
- puzzle/kit3d/plan.png          … 予定図（完成例とピース全部）
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from shapely import affinity
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_puzzle_3d as b  # noqa: E402

CREAM = (255, 246, 227)
INK = (19, 32, 74)
GRAY = (120, 124, 140)
PLATE = (230, 230, 234)
FILL = {"green": (92, 186, 120), "white": (247, 247, 244), "pink": (255, 79, 139), "blue": (70, 120, 220)}
NAME = {"green": "緑", "white": "白", "pink": "ピンク", "blue": "青"}
SYMBOL_NAME = {"num": "● 数", "text": "▲ 文字", "list": "[■] 数のリスト", "tlist": "[▲] 文字のリスト"}


def _rings(geom):
    for p in b._polys(geom):
        yield p.exterior, list(p.interiors)


def draw_geom(d: ImageDraw.ImageDraw, geom, tf, fill, outline=INK, width=2):
    """tf: (x, y) mm → (px, py)。穴は背景をぬり直さず、多角形ごとに外形から引いてから描く。"""
    for ext, holes in _rings(geom):
        d.polygon([tf(x, y) for x, y in ext.coords], fill=fill, outline=outline, width=width)
        for h in holes:
            d.polygon([tf(x, y) for x, y in h.coords], fill=CREAM, outline=outline, width=width)


def piece_shapes(card, font, legacy=False):
    """(外形, 上の文字) mm。legacy は、刷ってしまった古い道具ピースに合わせた形"""
    if legacy:
        body = b.legacy_shape(card)
        texts = [g for g, z0, z1, role in b.legacy_parts(card, font) if role == "text"]
    else:
        body = b.outline(card)
        texts = [g for g, z0, z1, role in b.parts(card, font) if role == "text"]
    from shapely.ops import unary_union
    return body, unary_union(texts)


def draw_piece(d, card, font, ox, oy, s, color, shadow=True, legacy=False):
    body, text = piece_shapes(card, font, legacy)
    tf = lambda x, y: (ox + x * s, oy - y * s)  # noqa: E731
    if shadow:
        draw_geom(d, affinity.translate(body, 0.6, -0.6), tf, (215, 205, 185), outline=None, width=0)
    fill = FILL[color]
    draw_geom(d, body, tf, fill, outline=tuple(int(c * 0.7) for c in fill), width=2)
    draw_geom(d, text, tf, (150, 150, 165) if color == "white" else FILL[b.TEXT_COLOR], outline=None, width=0)  # 上の文字は白（白いピースは灰色）


def joints_png(path: Path, ui: ImageFont.FreeTypeFont, small: ImageFont.FreeTypeFont):
    s = 9.0  # 実寸の 9 倍
    img = Image.new("RGB", (1260, 1060), CREAM)
    d = ImageDraw.Draw(img)
    d.text((40, 36), "つなぎ目の形（上から見たところ、実寸の 9 倍）", fill=INK, font=ui)
    d.text((40, 100), f"首は {b.J['neck_w']:g} mm、どこも 4 mm 以上・角は丸く。すきま {b.CLEARANCE:.2f} mm", fill=GRAY, font=small)
    # 1 段め: 出っぱり
    d.text((40, 160), "出っぱり（型の形）", fill=INK, font=small)
    for i, k in enumerate(b.TYPES):
        cx, base = 180 + i * 300, 470
        tf = lambda x, y, cx=cx, base=base: (cx + x * s, base - y * s)  # noqa: E731
        d.rectangle([cx - 126, base, cx + 126, base + 26], fill=FILL["white"], outline=INK)
        draw_geom(d, b.tab(k), tf, FILL["white"])
        d.text((cx - 126, base + 40), SYMBOL_NAME[k], fill=INK, font=small)
    # 2 段め: 自分のくぼみにはまったところ。引っぱると首の両わきの肩に頭が引っかかる
    d.text((40, 590), "はまったところ（引っぱっても、頭が首の両わきの肩に引っかかって抜けない）", fill=INK, font=small)
    for i, k in enumerate(b.TYPES):
        cx, base = 180 + i * 300, 930
        tf = lambda x, y, cx=cx, base=base: (cx + x * s, base - y * s)  # noqa: E731
        recv = box(-14, 0, 14, 30).difference(b.socket([k]))
        draw_geom(d, recv, tf, FILL["white"])
        draw_geom(d, b.tab(k).union(box(-14, -3, 14, 0)), tf, FILL["green"], outline=(40, 110, 60))
        d.text((cx - 126, base + 40), SYMBOL_NAME[k], fill=INK, font=small)
    img.save(path)


def overview_png(path: Path, cards, font, ui, small):
    by_id = {c["id"]: c for c in cards}
    s = 3.7
    side = 180 * s
    names = [(f"0-joint-test-{b.PLATE_TAG}", [], b.COLOR["tool"])] + [(f"{n}-{b.PLATE_TAG}", ids, b.COLOR[by_id[ids[0]]["kind"]]) for n, ids in b.PLATES]
    img = Image.new("RGB", (int(len(names) * (side + 40) + 40), int(side + 200)), CREAM)
    d = ImageDraw.Draw(img)
    for n, (name, ids, color) in enumerate(names):
        x0, y0 = 40 + n * (side + 40), 140
        d.text((x0, 30), f"{name}.stl", fill=INK, font=ui)
        d.text((x0, 80), f"本体: {NAME[color]} → 文字: {NAME[b.TEXT_COLOR]}", fill=INK, font=small)
        d.rectangle([x0, y0, x0 + side, y0 + side], fill=PLATE, outline=GRAY, width=2)
        d.text((x0, y0 + side + 14), "180 mm 角", fill=GRAY, font=small)
        shapes = []
        if not ids:
            for row, kind in enumerate(b.TYPES):
                x = 0.0
                for c in (None, *b.TEST_CLEARANCES):
                    body, text = b.coupon(kind, font, c)
                    minx, _, maxx, _ = body.bounds
                    shapes.append((affinity.translate(body, x - minx, -row * (b.COUPON_D + 8.0)),
                                   affinity.translate(text, x - minx, -row * (b.COUPON_D + 8.0))))
                    x += maxx - minx + 8.0
        else:
            for cid, dx, dy in b.plate_layout(by_id, ids):
                body, text = piece_shapes(by_id[cid], font)
                shapes.append((affinity.translate(body, dx, dy), affinity.translate(text, dx, dy)))
        from shapely.ops import unary_union
        allb = unary_union([g for g, _ in shapes])
        minx, miny, maxx, maxy = allb.bounds
        cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
        tf = lambda x, y, x0=x0, y0=y0, cx=cx, cy=cy: (x0 + side / 2 + (x - cx) * s, y0 + side / 2 - (y - cy) * s)  # noqa: E731
        fill = FILL[color]
        for body, text in shapes:
            draw_geom(d, body, tf, fill, outline=tuple(int(c * 0.75) for c in fill))
            draw_geom(d, text, tf, FILL[b.TEXT_COLOR], outline=None, width=0)
    img.save(path)


def plan_png(path: Path, kit, font, ui, small):
    cards = kit["cards"]
    by_id = {c["id"]: c for c in cards}
    s = 3.9
    pitch = b.W * s
    img = Image.new("RGB", (2020, 1880), CREAM)
    d = ImageDraw.Draw(img)
    d.text((50, 30), "予定図（上から見たところ）", fill=INK, font=ui)
    d.text((50, 92), f"値は{NAME[b.COLOR['value']]}、道具は{NAME[b.COLOR['tool']]}、Display. は{NAME[b.COLOR['end']]}。"
                     f"上の文字は{NAME[b.TEXT_COLOR]}。裏には QR シールを貼る", fill=GRAY, font=small)
    y = 150
    examples = [p for p in kit["puzzles"] if p["id"] in ("digits", "popcorn120")]
    for p in examples:
        d.text((50, y), f"完成例：{p['title']}（こたえ {p['output']}）", fill=INK, font=small)
        for i, cid in enumerate(p["answer"]):
            draw_piece(d, by_id[cid], font, 60 + i * pitch, y + 50 + b.D * s, s, b.COLOR[by_id[cid]["kind"]])
        y += 60 + b.D * s + 70
    d.text((50, y), f"ピース {len(cards)} 枚", fill=INK, font=small)
    y += 50
    col_w = (b.W + 26) * s
    for n, card in enumerate(cards):
        r, c = divmod(n, 5)
        draw_piece(d, card, font, 60 + c * col_w, y + r * (b.D + 18) * s + b.D * s, s, b.COLOR[card["kind"]])
    img.save(path)


def legacy_plan_png(path: Path, kit, font, ui, small):
    """古い道具ピース（刷ってしまった 1-white など）と、それに合わせて作る値・Display. の予定図"""
    cards = kit["cards"]
    by_id = {c["id"]: c for c in cards}
    s = 3.6
    pitch = b.W * s
    colors = {"value": "green", "tool": "white", "end": "pink"}
    img = Image.new("RGB", (2020, 1500), CREAM)
    d = ImageDraw.Draw(img)
    d.text((50, 30), "古い道具ピースを使うお題（上から見たところ）", fill=INK, font=ui)
    d.text((50, 92), "白＝刷ってしまった古いピース。緑・ピンク＝古い形に合わせて新しく作る（legacy/）。Display. は数で終わるお題だけ", fill=GRAY, font=small)
    y = 150
    for p in kit["legacyPuzzles"]:
        d.text((50, y), f"{p['title']}（こたえ {p['output']}）", fill=INK, font=small)
        for i, cid in enumerate(p["answer"]):
            draw_piece(d, by_id[cid], font, 60 + i * pitch, y + 44 + b.D * s, s, colors[by_id[cid]["kind"]], legacy=True)
        y += 60 + b.D * s + 50
    img.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fonts", type=Path, required=True, help="DotGothic16-Regular.ttf のあるフォルダ")
    args = ap.parse_args()
    font = args.fonts / "DotGothic16-Regular.ttf"
    ui, small = ImageFont.truetype(str(font), 40), ImageFont.truetype(str(font), 26)
    kit = json.loads(b.KIT.read_text(encoding="utf-8"))
    out = b.KIT.parent
    joints_png(out / "joints.png", ui, small)
    overview_png(out / "plates" / "overview.png", kit["cards"], font, ui, small)
    plan_png(out / "plan.png", kit, font, ui, small)
    legacy_plan_png(out / "legacy" / "plan.png", kit, font, ui, small)


if __name__ == "__main__":
    main()
