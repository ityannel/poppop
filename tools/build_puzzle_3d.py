"""3D プリント用のスキャン・パズルのピースを作る（STL）。

puzzle/kit3d/kit.json のカードごとに puzzle/kit3d/stl/<ID>.stl を書き出す。

しくみ
- ピースは平たいタイル。右に出っぱり（出口）、左にくぼみ（入口）がある。上から押しこんでつなぐ。
- 出っぱりの頭の形が PopCorn の型になっている。
    ● 数     … まる
    ▲ 文字   … 横に広い三角
    [■] 数のリスト   … カッコ（コの字）の中に四角
    [▲] 文字のリスト … カッコの中に三角
- くぼみは、そのピースが受けとれる型の出っぱりを全部重ねた形に、すきま（--clearance）を足したもの。
  だから受けとれない型の出っぱりは、どこかがぶつかって入らない。
  たとえば Sum のくぼみは [■] だけなので、Chars から出てくる [▲] は入らない（文字は足せない）。
  Length は ▲・[■]・[▲] を受けとるので、くぼみは 3 つを重ねた形になる。● だけは入らない。
- 表にはドット絵の文字でコード。裏は平らで、QR シールを貼る位置を四すみの浅い L 字の溝で示す。

使い方:

    pip install shapely numpy pillow segno
    python tools/build_puzzle_3d.py --fonts path/to/fonts            # STL を作る
    python tools/build_puzzle_3d.py --fonts path/to/fonts --check    # はまる・はまらないを計算で確かめる

1 色のプリンター用に、色ごとのプレートにまとめるなら --plates（puzzle/kit3d/plates/）。

2 色で刷れるプリンターなら、シールのかわりに底へ QR を刷ることもできる（--qr-print）。puzzle/kit3d/stl-qr/ に
<ID>_body.stl（本体）と <ID>_qr_white.stl / <ID>_qr_navy.stl（底 0.6 mm の QR の層）を作る。
2 つを 1 つの物体として読みこみ（位置はそのまま）、QR の層を白（黄のピースは紺）で刷って、
0.6 mm でフィラメントを本体の色に替える。QR の層の穴から本体の色が見えて、それが QR のマスになる。
多色プリンターなら、QR の層だけ別の色を割りあてればよい。

STL といっしょに puzzle/kit3d/qr-sheet.pdf / .png（A4・実寸）も作る。白いつやなしのシール用紙に
100 % で刷って灰色の線で切り（32 mm 角）、ピースの裏の L 字の内側に貼る。
QR の中身は POPCORN-PUZZLE:<ID> で、/read で読める。

フォルダに要るもの: DotGothic16-Regular.ttf（Google Fonts）

印刷のめやす（FDM、0.4 mm ノズル）: 層 0.2 mm、壁 3 周、充填 20 %、サポートなし。
値は黄、道具は青、おわりはピンクのフィラメントで刷る。上の文字は本体と同じ色で 0.8 mm 浮き出る。
すきまはプリンターによって違う。まず 1 組だけ刷って、きつければ --clearance を 0.3〜0.35 にする。
"""

from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from shapely import affinity
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "puzzle" / "kit3d" / "kit.json"
OUT = ROOT / "puzzle" / "kit3d" / "stl"

# ピースの寸法（mm）
W = 64.0  # 本体の横（左のふちから右のふちまで）
D = 44.0  # 本体の縦
H = 6.0  # 厚み
TEXT_H = 0.8  # 上の文字の高さ
STICKER = 32.0  # 裏に貼る QR シールの一辺（qr-sheet と同じ）
GUIDE = 33.0  # シールを貼る位置を示す、裏の四すみの L 字の溝（内側の一辺）
GUIDE_ARM, GUIDE_W, GUIDE_DEPTH = 5.0, 0.8, 0.4
CLEARANCE = 0.25  # くぼみ側のすきま（片側）

# つなぎ目の形（mm）。y=0 がピースのふち、+y が外。x は横（ふちにそって）
J = dict(
    neck_w=6.0, neck_l=3.5,
    r=6.6,  # ● 数：まるの半径
    tw=21.0, th=12.0,  # ▲ 文字：三角の底辺と高さ
    bw=19.0, bh=2.6, arm=2.4, armh=13.0,  # カッコ（リスト）
    sq=8.0,  # [■] の中の四角
    etw=12.0, eth=12.0,  # [▲] の中の三角
)
TYPES = ("num", "text", "list", "tlist")


def head(kind: str):
    y0 = J["neck_l"]
    if kind == "num":
        return Point(0, y0 + J["r"] - 0.2).buffer(J["r"], 96)
    if kind == "text":
        return Polygon([(-J["tw"] / 2, y0), (J["tw"] / 2, y0), (0, y0 + J["th"])])
    bw, bh, arm, armh = J["bw"], J["bh"], J["arm"], J["armh"]
    bracket = unary_union([
        box(-bw / 2, y0, bw / 2, y0 + bh),
        box(-bw / 2, y0, -bw / 2 + arm, y0 + armh),
        box(bw / 2 - arm, y0, bw / 2, y0 + armh),
    ])
    if kind == "list":
        q = J["sq"]
        inner = box(-q / 2, y0 + bh - 0.3, q / 2, y0 + bh + q)
    elif kind == "tlist":
        inner = Polygon([(-J["etw"] / 2, y0 + bh - 0.3), (J["etw"] / 2, y0 + bh - 0.3), (0, y0 + bh + J["eth"])])
    else:
        raise ValueError(kind)
    return unary_union([bracket, inner])


def tab(kind: str):
    """出っぱり（ふちの外側の部分）。"""
    return unary_union([box(-J["neck_w"] / 2, -0.01, J["neck_w"] / 2, J["neck_l"] + 0.5), head(kind)])


def socket(kinds, clearance=CLEARANCE):
    """くぼみ。受けとれる型の出っぱりを重ねて、すきまを足す。"""
    return unary_union([tab(k) for k in kinds]).buffer(clearance, 64).union(box(-30, -5, 30, 0))


def _place(shape, edge_x):
    # つなぎ目の座標 (横, 外) → ピースの座標。ふちは x=edge_x、外は +x、中心は y=D/2
    return affinity.affine_transform(shape, [0, 1, -1, 0, edge_x, D / 2])


def outline(card, clearance=CLEARANCE):
    body = box(0, 0, W, D)
    if card.get("out"):
        body = body.union(_place(tab(card["out"]), W))
    if card.get("in"):
        body = body.difference(_place(socket(card["in"], clearance), 0))
    return orient(body, 1.0)


def socket_depth(card, clearance=CLEARANCE):
    if not card.get("in"):
        return 0.0
    return _place(socket(card["in"], clearance), 0).intersection(box(0, 0, W, D)).bounds[2]


# ---------- ドット絵の文字 ----------

def pixel_text(text: str, font_path: Path, size_px: int = 8):
    """文字を 1 ドット = 1 の正方形の集まりにする（座標は左上が原点、y は下向き）。"""
    font = ImageFont.truetype(str(font_path), size_px)
    l, t, r, b = font.getbbox(text)
    img = Image.new("1", (r - l + 2, b - t + 2), 0)
    ImageDraw.Draw(img).text((-l + 1, -t + 1), text, font=font, fill=1)
    a = np.array(img, dtype=bool)
    rows = []
    for y in range(a.shape[0]):
        x = 0
        while x < a.shape[1]:
            if a[y, x]:
                x0 = x
                while x < a.shape[1] and a[y, x]:
                    x += 1
                rows.append(box(x0, y, x, y + 1))
            x += 1
    shape = unary_union(rows)
    return shape, a.shape[1], a.shape[0]


def code_label(card, font_path: Path, clearance=CLEARANCE):
    # PopCorn は大文字と小文字を区別するので、小文字のあるドット絵フォントで書く。
    # 細かくなりすぎないよう、すきまは詰める（Map (@ * 2) → Map(@*2)）
    text = card["code"].replace(">> ", "").replace(" ", "")
    shape, wpx, hpx = pixel_text(text, font_path, 16)
    left = socket_depth(card, clearance) + 3.0
    right = W - 3.0
    px = min(0.75, (right - left) / wpx)
    shape = affinity.scale(shape, px, -px, origin=(0, 0))  # y を上向きに
    minx, miny, maxx, maxy = shape.bounds
    cx, cy = (left + right) / 2, D * 0.62
    return affinity.translate(shape, cx - (minx + maxx) / 2, cy - (miny + maxy) / 2), px


def arrow_mark(card):
    """出口のそばの「>>」。どちら向きに読むか、指でわかるように少し高くする。"""
    if not card.get("out"):
        return None
    s = 1.0
    chev = []
    for i in range(2):
        x0 = W - 11 + i * 4
        chev.append(Polygon([(x0, D * 0.22 - 2.5 * s), (x0 + 2.4, D * 0.22), (x0, D * 0.22 + 2.5 * s),
                             (x0 - 1.2, D * 0.22 + 2.5 * s), (x0 + 1.2, D * 0.22), (x0 - 1.2, D * 0.22 - 2.5 * s)]))
    return unary_union(chev)


def sticker_guides(cx: float, cy: float):
    """シールを貼る位置の四すみの L 字（内側が GUIDE 角）。"""
    g, a, w = GUIDE / 2, GUIDE_ARM, GUIDE_W
    ls = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = cx + sx * g, cy + sy * g  # 内側のかど
            ls.append(box(min(x, x + sx * w), min(y - sy * (a - w), y + sy * w), max(x, x + sx * w), max(y - sy * (a - w), y + sy * w)))
            ls.append(box(min(x - sx * (a - w), x + sx * w), min(y, y + sy * w), max(x - sx * (a - w), x + sx * w), max(y, y + sy * w)))
    return unary_union(ls)


QR_SIZE = 30.0  # 底に刷る QR（静かな余白 3 マスこみ）の一辺
QR_LAYER = 0.6  # 底の何 mm を QR の色で刷るか（0.2 mm 層なら 3 層）


def qr_dark(text: str, cx: float, cy: float):
    """底に刷る QR の黒いマス。下から見て正しく読めるよう左右を反転しておく。"""
    import segno

    m = np.array(list(segno.make(text, error="h", micro=False).matrix), dtype=bool)
    m = np.pad(m, 3)
    n = m.shape[0]
    cell = QR_SIZE / n
    x0, y0 = cx + QR_SIZE / 2, cy + QR_SIZE / 2  # 左右反転: x は右から左へ
    cells = [box(x0 - (c + 1) * cell, y0 - (r + 1) * cell, x0 - c * cell, y0 - r * cell)
             for r, c in zip(*np.nonzero(m))]
    square = box(cx - QR_SIZE / 2, cy - QR_SIZE / 2, cx + QR_SIZE / 2, cy + QR_SIZE / 2)
    return unary_union(cells), square


def qr_plate_color(card):
    """底の QR の層を何色で刷るか。穴から本体の色が見える。
    QR は「明るい地に暗いマス」でないと /read で読めないので、
    青・ピンクの本体は白い底に穴（穴＝暗いマス）、黄の本体は紺の底に穴（穴＝明るいマス）。"""
    return "navy" if card["kind"] == "value" else "white"


def parts(card, font_path: Path, clearance=CLEARANCE, qr: str | None = None):
    """(形, 下の高さ, 上の高さ, 役目) のリスト。役目は body / qr / text。
    qr に QR の中身を渡すと、シール用のくぼみのかわりに底へ QR を刷る（qr の層は別の色）。"""
    shape = outline(card, clearance)
    cx = (socket_depth(card, clearance) + W) / 2 if card.get("in") else W / 2
    if qr:
        dark, square = qr_dark(qr, cx, D / 2)
        holes = dark if qr_plate_color(card) == "white" else square.difference(dark)
        out = [
            (shape.difference(holes), 0.0, QR_LAYER, "qr"),
            (shape, QR_LAYER, H, "body"),
        ]
    else:
        # 裏は平ら。シールの位置だけ、四すみの浅い L 字の溝で示す。
        # くぼみにすると、下向きに刷ったときに天井が 34 mm の橋渡しになって、貼る面が荒れる
        guides = sticker_guides(cx, D / 2)
        out = [
            (shape.difference(guides), 0.0, GUIDE_DEPTH, "body"),
            (shape, GUIDE_DEPTH, H, "body"),
        ]
    label, _ = code_label(card, font_path, clearance)
    out.append((label, H, H + TEXT_H, "text"))
    arrow = arrow_mark(card)
    if arrow is not None:
        out.append((arrow, H, H + TEXT_H, "text"))
    return out


# ---------- STL ----------

def _polys(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]


def extrude(geom, z0, z1):
    """多角形を z0〜z1 に押し出した三角形（法線が外向きになる順）。"""
    tris = []
    for poly in _polys(geom):
        poly = orient(poly, 1.0)
        for t in shapely.constrained_delaunay_triangles(poly).geoms:
            (a, b, c, _) = list(t.exterior.coords)
            # 上の面は反時計回り、下の面は時計回り
            area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
            if area < 0:
                b, c = c, b
            tris.append(((a[0], a[1], z1), (b[0], b[1], z1), (c[0], c[1], z1)))
            tris.append(((a[0], a[1], z0), (c[0], c[1], z0), (b[0], b[1], z0)))
        for ring in [poly.exterior, *poly.interiors]:
            pts = list(ring.coords)
            for p, q in zip(pts, pts[1:]):
                tris.append(((p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1)))
                tris.append(((p[0], p[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)))
    return tris


def write_stl(path: Path, tris, name: str):
    with open(path, "wb") as f:
        f.write(name.encode("ascii", "replace")[:80].ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            a, b, c = np.array(a), np.array(b), np.array(c)
            n = np.cross(b - a, c - a)
            n = n / (np.linalg.norm(n) or 1)
            f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))


# ---------- 確かめ ----------

def overlap(tab_shape, sock, slack=(4.0, 1.5, 4.0)):
    """出っぱりをくぼみに入れようとして、いちばんうまくいったときにはみ出す面積（mm²）。
    横に ±4 mm、ふちから 1.5 mm まで離す、±4° 回す、の中で探す。"""
    dxm, dym, rm = slack
    best = 1e9
    for r in np.linspace(-rm, rm, 9):
        tr = affinity.rotate(tab_shape, r, origin=(0, 0))
        for dx in np.linspace(-dxm, dxm, 33):
            for dy in np.linspace(-dym, 0.0, 9):
                best = min(best, affinity.translate(tr, dx, dy).difference(sock).area)
    return best


def check(cards, clearance=CLEARANCE, need=3.0):
    """受けとれる型はぴったり入り（はみ出し 0）、受けとれない型は need mm² 以上ぶつかるか。"""
    sockets = sorted({tuple(c["in"]) for c in cards if c.get("in")})
    ok = True
    for kinds in sockets:
        sock = socket(kinds, clearance)
        row = []
        for k in TYPES:
            a = overlap(tab(k), sock)
            good = a < 0.01 if k in kinds else a > need
            ok &= good
            row.append(f"{k}:{a:6.2f}{'' if good else ' ✗'}")
        print(f"{'+'.join(kinds):24s}", "  ".join(row))
    return ok


def qr_sheet(cards, prefix, font_path: Path, path: Path):
    """裏に貼る QR シール（A4, 400 dpi の PNG と実寸の PDF）。1 枚 32 mm 角、下に小さく ID とコード。"""
    import segno

    dpi = 400
    mm = dpi / 25.4
    page = Image.new("RGB", (round(210 * mm), round(297 * mm)), "white")
    d = ImageDraw.Draw(page)
    font = ImageFont.truetype(str(font_path), round(2.6 * mm))
    cell, side, cols = 40.0, 32.0, 4
    x0, y0 = (210 - cols * cell) / 2, 14.0
    for i, card in enumerate(cards):
        cx = x0 + (i % cols) * cell
        cy = y0 + (i // cols) * (cell + 4)
        q = segno.make(prefix + card["id"], error="h", micro=False)  # micro QR は /read（jsQR）で読めない
        m = np.array(list(q.matrix), dtype=bool)
        n = m.shape[0] + 4  # 白いふち 2 マス
        img = Image.new("1", (n, n), 1)
        for (yy, xx) in zip(*np.nonzero(m)):
            img.putpixel((xx + 2, yy + 2), 0)
        size = round(side * mm)
        page.paste(img.resize((size, size), Image.NEAREST).convert("RGB"), (round(cx * mm), round(cy * mm)))
        d.rectangle([round(cx * mm), round(cy * mm), round((cx + side) * mm), round((cy + side) * mm)], outline=(200, 200, 200))
        d.text((round(cx * mm), round((cy + side + 0.8) * mm)), f"{card['id']}  {card['code'].replace('>> ', '')}", fill=(19, 32, 74), font=font)
    page.save(path, dpi=(dpi, dpi))
    page.save(path.with_suffix(".pdf"), resolution=dpi)  # PDF は A4 の実寸になる


# 1 色のプリンターで、色を替えずに刷るためのプレート（180 mm 角に入る）。
# プレートごとに 1 色。QR は刷らず、裏にシール（qr-sheet）を貼る。
PLATES = [
    ("0-test-blue", ["KT1", "KT2", "KT7"]),  # まず試し刷り: KT1 → KT2 ははまり、KT1 → KT7 ははまらない
    ("1-blue", ["KT3", "KT4", "KT5", "KT6", "KT8", "KT9"]),
    ("2-blue", ["KT10", "KT11", "KT12", "KT13", "KT14"]),
    ("3-yellow", ["KV1", "KV2", "KV3"]),
    ("4-pink", ["D"]),
]
PLATE_GAP = 8.0
COLOR = {"value": "yellow", "tool": "blue", "end": "pink"}


def plates(cards, font_path: Path, out: Path, clearance=CLEARANCE):
    """プレートごとに 1 つの STL（本体と上の文字をまとめたもの、1 色）を作る"""
    by_id = {c["id"]: c for c in cards}
    out.mkdir(parents=True, exist_ok=True)
    listed = [cid for _, ids in PLATES for cid in ids]
    assert sorted(listed) == sorted(by_id), "プレートに入っていないピースがある"
    info = []
    for name, ids in PLATES:
        colors = {COLOR[by_id[i]["kind"]] for i in ids}
        assert len(colors) == 1, f"{name}: 色のちがうピースがまざっている"
        tris = []
        for k, cid in enumerate(ids):
            card = by_id[cid]
            col, row = k % 2, k // 2
            minx, miny, maxx, maxy = outline(card, clearance).bounds
            dx = col * (maxx - minx + PLATE_GAP) - minx
            dy = -row * (maxy - miny + PLATE_GAP) - miny
            for geom, z0, z1, _ in parts(card, font_path, clearance):
                tris += extrude(affinity.translate(geom, dx, dy), z0, z1)
        xs = [v[0] for t in tris for v in t]; ys = [v[1] for t in tris for v in t]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        tris = [[(x - cx, y - cy, z) for x, y, z in t] for t in tris]
        size = (max(xs) - min(xs), max(ys) - min(ys))
        assert max(size) <= 180, f"{name} が 180 mm に入らない: {size}"
        write_stl(out / f"{name}.stl", tris, f"popcorn plate {name}")
        info.append({"plate": name, "pieces": ids, "color": colors.pop(), "size_mm": [round(v, 1) for v in size]})
        print(name, ids, info[-1]["color"], info[-1]["size_mm"])
    (out / "plates.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fonts", type=Path, required=False, help="DotGothic16-Regular.ttf のあるフォルダ")
    ap.add_argument("--clearance", type=float, default=CLEARANCE, help="くぼみのすきま（片側, mm）")
    ap.add_argument("--check", action="store_true", help="はまる・はまらないを確かめるだけ")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--plates", action="store_true",
                    help="1 色のプリンター用に、ピースを plates/ にプレートごとにまとめる（QR はシール）")
    ap.add_argument("--qr-print", action="store_true",
                    help="シールを使わず、底に QR を刷るモデルを stl-qr/ に作る（本体と QR の層を別ファイルに）")
    args = ap.parse_args()
    kit = json.loads(KIT.read_text(encoding="utf-8"))
    cards = kit["cards"]
    if args.check:
        raise SystemExit(0 if check(cards, args.clearance) else 1)
    if not args.fonts:
        ap.error("--fonts が要ります")
    font = args.fonts / "DotGothic16-Regular.ttf"
    prefix = json.loads((ROOT / "puzzle" / "puzzle-data.json").read_text(encoding="utf-8"))["qrPrefix"]
    if args.plates:
        plates(cards, font, args.out.parent / "plates", args.clearance)
        return
    if args.qr_print:
        out = args.out.parent / "stl-qr"
        out.mkdir(parents=True, exist_ok=True)
        for card in cards:
            groups = {"body": [], "qr": []}
            for geom, z0, z1, role in parts(card, font, args.clearance, qr=prefix + card["id"]):
                groups["qr" if role == "qr" else "body"] += extrude(geom, z0, z1)
            for role, tris in groups.items():
                name = f"{card['id']}_{role}" + (f"_{qr_plate_color(card)}" if role == "qr" else "")
                write_stl(out / f"{name}.stl", tris, f"popcorn {name}")
            print(card["id"], "qr layer:", qr_plate_color(card))
        return
    args.out.mkdir(parents=True, exist_ok=True)
    for card in cards:
        tris = []
        for geom, z0, z1, _ in parts(card, font, args.clearance):
            tris += extrude(geom, z0, z1)
        path = args.out / f"{card['id']}.stl"
        write_stl(path, tris, f"popcorn {card['id']}")
        print(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path, len(tris), "triangles")
    qr_sheet(cards, prefix, font, args.out.parent / "qr-sheet.png")


if __name__ == "__main__":
    main()
