"""3D プリント用のスキャン・パズルのピースを作る（STL）。

puzzle/kit3d/kit.json のカードごとに puzzle/kit3d/stl/<ID>.stl を書き出す。

しくみ
- ピースは平たいタイル。右に出っぱり（出口）、左にくぼみ（入口）がある。上から押しこんでつなぐ。
- 出っぱりの頭の形が PopCorn の型になっている。
    ● 数     … まる
    ▲ 文字   … 三角（角は丸い）
    [■] 数のリスト   … 横に広い台（カッコの底）の上に、低い四角
    [▲] 文字のリスト … 横に広い台の上に、とんがり
  どこも 4 mm より細くせず、角はすべて丸める（細い腕や鋭い角は、FDM だと折れたりきつくなったりする）。
- くぼみは、そのピースが受けとれる型の出っぱりを全部重ねた形に、すきま（--clearance）を足したもの。
  だから受けとれない型の出っぱりは、どこかがぶつかって入らない。
  たとえば Sum のくぼみは [■] だけなので、Chars から出てくる [▲] は入らない（文字は足せない）。
  Length は ▲・[■]・[▲] を受けとるので、くぼみは 3 つを重ねた形になる。● だけは入らない。
- 表にはドット絵の文字でコード。裏は平らで、QR シールを貼る位置を四すみの浅い L 字の溝で示す。

使い方:

    pip install shapely numpy pillow segno reportlab
    python tools/build_puzzle_3d.py --fonts path/to/fonts            # STL を作る
    python tools/build_puzzle_3d.py --fonts path/to/fonts --check    # はまる・はまらないを計算で確かめる
    python tools/check_puzzle_3d.py                                  # 書き出した STL で、刷ったときのことまで厳密に確かめる

1 色のプリンター用に、色ごとのプレートにまとめるなら --plates（puzzle/kit3d/plates/）。

2 色で刷れるプリンターなら、シールのかわりに底へ QR を刷ることもできる（--qr-print）。puzzle/kit3d/stl-qr/ に
<ID>_body.stl（本体）と <ID>_qr_white.stl / <ID>_qr_blue.stl（底 0.6 mm の QR の層）を作る。
2 つを 1 つの物体として読みこみ（位置はそのまま）、QR の層をファイル名の色で刷って、
0.6 mm でフィラメントを本体の色に替える。QR の層の穴から本体の色が見えて、それが QR のマスになる。
多色プリンターなら、QR の層だけ別の色を割りあてればよい。

STL といっしょに puzzle/kit3d/qr-sheet.pdf / .png（A4・実寸）も作る。白いつやなしのシール用紙に
100 % で刷って灰色の線で切り（32 mm 角）、ピースの裏の L 字の内側に貼る。
QR の中身は POPCORN-PUZZLE:<ID> で、/read で読める。

フォルダに要るもの: DotGothic16-Regular.ttf（Google Fonts）

印刷のめやす（FDM、0.4 mm ノズル）: 層 0.2 mm、壁 3 周、充填 20 %、サポートなし。
本体は 値＝緑、道具＝青、おわり＝ピンク。白は上の文字だけに使う（学校のプリンターにあるのは青・白・緑・ピンク）。
上の文字は 6.2 mm の層の前でフィラメントを白に替えて刷る。文字は 0.8 mm 浮き出る。
すきまはプリンターによって違う。まず plates/0-joint-test-mini-v2.stl か 0-joint-test-v2.stl（つなぎ目だけ）を刷り、
.35 のくぼみがちょうどよいか見る（試し刷りでは .35 がちょうどよかった）。合わなければ --clearance .30 や .40 で作り直す。
"""

from __future__ import annotations

import argparse
import collections
import json
import struct
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from shapely import affinity
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.prepared import prep

sys.path.insert(0, str(Path(__file__).resolve().parent))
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
CLEARANCE = 0.35  # くぼみ側のすきま（片側）。2 回めの試し刷り（.25 / .35）で .35 がちょうどよかった。どの型もこれ 1 つ
FOOT = 0.3  # 底の 2 層（0.4 mm）だけ外形をこれだけ細らせる。1 層めが広がる「象の足」でつなぎ目がきつくならないように

# つなぎ目の形（mm）。y=0 がピースのふち、+y が外。x は横（ふちにそって）
#
# 決まり（試し刷りで ▲ がきつく、カッコが折れそうだった反省から）
# - 出っぱりは、どこも 4 mm より細くしない。角はすべて半径 2 mm 以上で丸める（0.4 mm ノズルで 10 本ぶん）。
#   とがった角は、ノズルの丸みで出っぱり側がふくらみ、くぼみ側は埋まって、すきまが消える。▲ がきつかったのはこれ。
# - 細い腕やすきまの奥の細い壁（カッコの形）はなくす。型の区別は、形のおおまかな違いだけでつける:
#     数・文字（1 つの値）… ふちから少し離れた、ひとかたまりの頭。● まる / ▲ 三角
#     リスト ……………… ふちのすぐ外に横に広い台（カッコの底）。その上に [■] 低い四角 / [▲] 高いとんがり
# - まちがった型は、どう動かしても 1.5 mm 以上はみ出す（--check で確かめる）。
J = dict(
    neck_w=6.0,  # 首の幅。頭の平らな底（肩に引っかかるところ）より、はっきり細くする（8 だと ● が肩をすべって抜けかけた）
    list_neck=4.5,  # リストの台が始まるところ（ふちから）
    one_neck=4.5,  # ● ▲ の頭が始まるところ（リストの台と同じ）
    r=8.0,  # ● まるの半径
    flat=12.0,  # ● の下の平らなところの幅
    tw=19.0, th=19.0,  # ▲ 三角の底辺と高さ
    bw=26.0, bh=5.0,  # リストの台（カッコの底）
    rw=14.0, rh=5.0,  # [■] 台の上の四角
    sb=8.0, sh=14.0,  # [▲] 台の上のとんがり（底辺と高さ）。細く高くして、▲ が入りかけないように
    round=2.0,  # 出っぱりの角の丸み
    fillet=2.0,  # 首と頭のさかいの、へこんだ角の丸み
    base=1.0,  # 首がピースのふちにつながるところの丸み（大きいと、相手のくぼみの入口も大きく削ることになる）
)
TYPES = ("num", "text", "list", "tlist")


def _round(g, r):
    """出た角を半径 r で丸める"""
    return g.buffer(-r, 64).buffer(r, 64)


def _fillet(g, r):
    """へこんだ角を半径 r で丸める"""
    return g.buffer(r, 64).buffer(-r, 64)


def head(kind: str):
    r = J["round"]
    if kind == "num":
        # まるの下を平らにする（どの型も、ふちに近い側は同じ高さの平らな面で、くぼみの「肩」に引っかかる）
        y = J["one_neck"]
        return _round(unary_union([Point(0, y + J["r"]).buffer(J["r"], 128),
                                   box(-J["flat"] / 2, y, J["flat"] / 2, y + J["r"])]), r)
    if kind == "text":
        y = J["one_neck"]
        return _round(Polygon([(-J["tw"] / 2, y), (J["tw"] / 2, y), (0, y + J["th"])]), r)
    y0 = J["list_neck"]
    base = box(-J["bw"] / 2, y0, J["bw"] / 2, y0 + J["bh"])
    yb = y0 + J["bh"] - 1.0
    if kind == "list":
        top = box(-J["rw"] / 2, yb, J["rw"] / 2, yb + J["rh"])
    elif kind == "tlist":
        top = Polygon([(-J["sb"] / 2, yb), (J["sb"] / 2, yb), (0, yb + J["sh"])])
    else:
        raise ValueError(kind)
    return _round(unary_union([base, top]), r)


def tab(kind: str):
    """出っぱり（ふちの外側の部分）。"""
    # 首は頭の中まで通して、首と頭のさかいに小さな角が出ないようにする
    neck = J["one_neck"] + 3.0 if kind in ("num", "text") else J["list_neck"] + 2.0
    shape = unary_union([box(-J["neck_w"] / 2, -5.0, J["neck_w"] / 2, neck), head(kind)])
    shape = _round(_fillet(shape, J["fillet"]), J["round"])
    return shape.intersection(box(-40, -0.01, 40, 60))


def socket(kinds, clearance=CLEARANCE):
    """くぼみ。受けとれる型の出っぱりを重ねて、すきまを足す。"""
    return unary_union([tab(k) for k in kinds]).buffer(clearance, 64).union(box(-30, -5, 30, 0))


def _place(shape, edge_x):
    # つなぎ目の座標 (横, 外) → ピースの座標。ふちは x=edge_x、外は +x、中心は y=D/2
    return affinity.affine_transform(shape, [0, 1, -1, 0, edge_x, D / 2])


def outline(card, clearance=CLEARANCE):
    body = box(0, 0, W, D)
    if card.get("out"):
        # 首のつけ根のへこんだ角も丸める（折れるときはここから）
        body = _fillet(body.union(_place(tab(card["out"]), W)), J["base"])
    if card.get("in"):
        body = body.difference(_place(socket(card["in"], clearance), 0))
    # くぼみの入口の角とピースの四すみを丸める（相手の首のつけ根の丸みより少し大きく）。
    # 大きくしすぎると、入口の両わきの「肩」（出っぱりの頭を引っかけて抜けなくするところ）まで削れて、抜け落ちる
    body = _round(body, J["base"] + clearance + 0.25)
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


def code_label(card, font_path: Path, clearance=CLEARANCE, depth=None):
    # PopCorn は大文字と小文字を区別するので、小文字のあるドット絵フォントで書く。
    # 細かくなりすぎないよう、すきまは詰める（Map (@ * 2) → Map(@*2)）
    text = card["code"].replace(">> ", "").replace(" ", "")
    shape, wpx, hpx = pixel_text(text, font_path, 16)
    left = (socket_depth(card, clearance) if depth is None else depth) + 3.0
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
    緑・青の本体は白い底に穴（穴＝暗いマス）、ピンクの本体は青い底に穴（穴＝明るいマス）。"""
    return "blue" if card["kind"] == "end" else "white"


def parts(card, font_path: Path, clearance=CLEARANCE, qr: str | None = None, shape=None, depth=None):
    """(形, 下の高さ, 上の高さ, 役目) のリスト。役目は body / qr / text。
    qr に QR の中身を渡すと、シール用のくぼみのかわりに底へ QR を刷る（qr の層は別の色）。"""
    if shape is None:
        shape = outline(card, clearance)
    sd = socket_depth(card, clearance) if depth is None else depth
    cx = (sd + W) / 2 if sd else W / 2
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
        # 底の 2 層は少し細らせる（1 層めのふくらみ＝象の足で、つなぎ目がきつくならないように）
        out = [
            (shape.buffer(-FOOT, 64).difference(guides), 0.0, GUIDE_DEPTH, "body"),
            (shape, GUIDE_DEPTH, H, "body"),
        ]
    label, _ = code_label(card, font_path, clearance, sd)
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

def _moves(tab_shape, slack=(4.0, 1.5, 4.0), steps=(17, 4, 5)):
    """出っぱりを、横に ±4 mm、ふちから 1.5 mm まで離す、±4° 回す、の中で動かした形"""
    dxm, dym, rm = slack
    for r in np.linspace(-rm, rm, steps[2]):
        tr = affinity.rotate(tab_shape, r, origin=(0, 0))
        for dx in np.linspace(-dxm, dxm, steps[0]):
            for dy in np.linspace(-dym, 0.0, steps[1]):
                yield affinity.translate(tr, dx, dy)


def overlap(tab_shape, sock):
    """出っぱりをくぼみに入れようとして、いちばんうまくいったときにはみ出す面積（mm²）。"""
    return min(t.difference(sock).area for t in _moves(tab_shape))


def protrude(tab_shape, sock):
    """いちばんうまく入れたときに、出っぱりがくぼみからはみ出す深さ（mm）。0 なら入る。"""
    best = 1e9
    for t in _moves(tab_shape):
        out = t.difference(sock)
        if out.area < 1e-4:
            return 0.0
        best = min(best, max(sock.exterior.distance(Point(c)) for g in _polys(out) for c in g.exterior.coords))
    return best


def hold(card, kind, clearance=CLEARANCE, pull=3.0):
    """はまった出っぱりを、ふちから pull mm 引きぬこうとしたとき、肩にぶつかる深さ（mm）。
    横に ±4 mm、±4° 回してもよい中で、いちばんぶつからない動かし方での値。0 なら抜け落ちる。"""
    body = outline(card, clearance)
    t = _place(tab(kind), 0)
    best = 1e9
    for r in np.linspace(-4, 4, 5):
        tr = affinity.rotate(t, r, origin=(0, D / 2))
        for dy in np.linspace(-4, 4, 17):
            hit = affinity.translate(tr, -pull, dy).intersection(body)
            if hit.area < 1e-3:
                return 0.0
            best = min(best, max(c[0] for g in _polys(hit) for c in g.exterior.coords) - min(c[0] for g in _polys(hit) for c in g.exterior.coords))
    return best


def play(card, kind, clearance=CLEARANCE, step=0.05, most=3.0):
    """はまった出っぱりを引っぱったとき、肩に当たるまでに動く長さ（遊び, mm）。
    横に ±2 mm、±4° 回してもよい中で（はじめにぶつからない置き方だけ）、いちばん長く動ける値。"""
    body = outline(card, clearance)
    t0 = _place(tab(kind), 0)
    best = 0.0
    for r in np.linspace(-4, 4, 9):
        tr = affinity.rotate(t0, r, origin=(0, D / 2))
        for dy in np.linspace(-2, 2, 33):
            t = affinity.translate(tr, 0, dy)
            if t.intersection(body).area > 1e-3:
                continue
            p = 0.0
            while p < most and affinity.translate(t, -(p + step), 0).intersection(body).area < 1e-3:
                p += step
            best = max(best, p)
    return best


MAX_PLAY = 0.75  # 遊びはこれまで（試し刷りでちょうどよかった ● → ● は 0.4 くらい）


def check(cards, clearance=CLEARANCE, need=1.5):
    """受けとれる型はそのまま入り（はみ出し 0）、受けとれない型は need mm 以上はみ出すか。"""
    sockets = sorted({tuple(c["in"]) for c in cards if c.get("in")})
    ok = True
    for kinds in sockets:
        sock = socket(kinds, clearance)
        row = []
        for k in TYPES:
            if k in kinds:
                a = tab(k).difference(sock).area
                good = a < 1e-3
                row.append(f"{k}: 入る{'' if good else ' ✗'}")
            else:
                d = protrude(tab(k), sock)
                good = d >= need
                row.append(f"{k}:{d:5.2f}{'' if good else ' ✗'}")
            ok &= good
        print(f"{'+'.join(kinds):24s}", "  ".join(row))
    # はまったものは、引っぱっても抜けない（肩に 1.5 mm 以上かかる）。遊びも小さい。
    # 抜けるかどうかはくぼみの形（受けとれる型）だけで決まるので、型の組ごとに 1 回
    print("抜けない（肩にかかる深さ / 遊び）")
    for kinds in sockets:
        card = {"in": list(kinds)}
        row = []
        for k in kinds:
            h, p = hold(card, k, clearance), play(card, k, clearance)
            good = h >= need and p <= MAX_PLAY
            row.append(f"{k}:{h:5.2f} /{p:5.2f}{'' if good else ' ✗'}")
            ok &= good
        print(f"{'+'.join(kinds):24s}", "  ".join(row))
    return ok


def qr_sheet(cards, prefix, font_path: Path, path: Path):
    """裏に貼る QR シール（A4 1 枚）。PDF はベクターで、100 % で刷ると 1 枚がちょうど STICKER mm 角になる。
    PNG は見本（PDF を 200 dpi にしたもの）。
    - QR の静かな余白はシールの中に 3 マス（ピースの色の上に貼るので、余白もシールに入れる）
    - 切る線は 32 mm 角の灰色の細い線。四すみの外に、トンボ（切る位置のしるし）
    - 上に 50 mm のものさし。刷ったら定規で測り、50 mm でなければ拡大・縮小されている"""
    import segno
    from reportlab.lib.colors import Color
    from reportlab.lib.units import mm as MM
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("Dot", str(font_path)))
    plate_of = {cid: name for name, ids in PLATES for cid in ids}
    by_id = {c["id"]: c for c in cards}
    order = [cid for _, ids in PLATES for cid in ids if cid in by_id] + [c["id"] for c in cards if c["id"] not in plate_of]

    pw, ph = 210.0, 297.0
    side, quiet = STICKER, 3  # シールの一辺、静かな余白（マス）
    cols, px, py = 4, 46.0, 46.0  # 列の数、となりのシールまで（横・縦）
    x0, y0 = (pw - (cols - 1) * px - side) / 2, 48.0  # 左上のシールの左上（上から）
    ink, grey, navy = Color(0, 0, 0), Color(.6, .6, .6), Color(19 / 255, 32 / 255, 74 / 255)

    pdf = path.with_suffix(".pdf")
    c = canvas.Canvas(str(pdf), pagesize=(pw * MM, ph * MM))
    c.setTitle("PopCorn puzzle QR stickers (32 mm)")
    Y = lambda y: (ph - y) * MM  # 上からの mm → PDF の座標

    c.setFillColor(navy)
    c.setFont("Dot", 13)
    c.drawString(x0 * MM, Y(16), "PopCorn パズル QR シール（1 まい 32 mm 角）")
    c.setFont("Dot", 8.5)
    for i, line in enumerate([
        "「実際のサイズ（100 %）」で刷る。「ページに合わせる」はオフに。白いつやなしのシール用紙に。",
        "灰色の線の上を切り、ピースの裏の L 字の内側に貼る。下の名前とピースの上の文字を見くらべてから貼る。",
    ]):
        c.drawString(x0 * MM, Y(23 + i * 4.6), line)
    # ものさし（50 mm）
    rx, ry = x0, 36.0
    c.setStrokeColor(ink)
    c.setLineWidth(0.25 * MM)
    c.line(rx * MM, Y(ry), (rx + 50) * MM, Y(ry))
    for k in range(0, 51, 5):
        c.line((rx + k) * MM, Y(ry), (rx + k) * MM, Y(ry - (2.5 if k % 10 == 0 else 1.5)))
    c.setFont("Dot", 8)
    c.drawString((rx + 53) * MM, Y(ry + 0.6), "← ここが 50 mm なら OK（ちがえば拡大・縮小されている）")

    for i, cid in enumerate(order):
        card = by_id[cid]
        sx, sy = x0 + (i % cols) * px, y0 + (i // cols) * py  # シールの左上（上から mm）
        q = segno.make(prefix + cid, error="h", micro=False)  # micro QR は /read（jsQR）で読めない
        m = np.array(list(q.matrix), dtype=bool)
        cell = side / (m.shape[0] + 2 * quiet)
        c.setFillColor(ink)
        for r, row in enumerate(m):  # 横につながった黒いマスは 1 つの四角に（すき間の白い線が出ないように）
            j = 0
            while j < len(row):
                if row[j]:
                    k = j
                    while k < len(row) and row[k]:
                        k += 1
                    c.rect((sx + (quiet + j) * cell) * MM, Y(sy + (quiet + r + 1) * cell),
                           (k - j) * cell * MM, cell * MM, stroke=0, fill=1)
                    j = k
                else:
                    j += 1
        # 切る線と、四すみのトンボ
        c.setStrokeColor(grey)
        c.setLineWidth(0.1 * MM)
        c.rect(sx * MM, Y(sy + side), side * MM, side * MM, stroke=1, fill=0)
        for cx, cy, dx, dy in ((sx, sy, -1, -1), (sx + side, sy, 1, -1), (sx, sy + side, -1, 1), (sx + side, sy + side, 1, 1)):
            c.line((cx + dx * 1.0) * MM, Y(cy), (cx + dx * 3.0) * MM, Y(cy))
            c.line(cx * MM, Y(cy + dy * 1.0), cx * MM, Y(cy + dy * 3.0))
        c.setFillColor(navy)
        c.setFont("Dot", 8.5)
        c.drawString(sx * MM, Y(sy + side + 6.2), f"{cid}  {card['code'].replace('>> ', '')}")
        c.setFont("Dot", 6.5)
        c.setFillColor(grey)
        c.drawString(sx * MM, Y(sy + side + 9.4), f"{plate_of[cid]} プレート" if cid in plate_of else "")
    c.showPage()
    c.save()
    # 見本の PNG（PDF をそのまま絵にする。pdftoppm があれば）
    import shutil
    import subprocess
    if shutil.which("pdftoppm"):
        subprocess.run(["pdftoppm", "-png", "-r", "200", "-singlefile", str(pdf), str(path.with_suffix(""))], check=True)


# 1 色のプリンターで、色を替えずに刷るためのプレート（180 mm 角に入る）。
# プレートごとに 1 色。QR は刷らず、裏にシール（qr-sheet）を貼る。
PLATES = [
    ("1-blue", ["KT1", "KT2", "KT7", "KT3", "KT4", "KT5"]),  # KT1 → KT2 ははまり、KT1 → KT7 ははまらない
    ("2-blue", ["KT6", "KT8", "KT9", "KT10", "KT11", "KT12"]),
    ("3-blue", ["KT13", "KT14"]),
    ("4-green", ["KV1", "KV2", "KV3", "KV4"]),
    ("5-pink", ["D"]),
]
PLATE_TAG = "v2"  # プレートのファイル名につける版。ピースの形やすきまを変えたら上げる（古いファイルが新しいピースとまざらないように）
PLATE_GAP = 6.0  # プレートの上で、ピースとピースのあいだ（出っぱりもふくめて）の最小のすきま


def plate_layout(cards_by_id, ids, clearance=CLEARANCE, shape_fn=None):
    """プレートに 2 列で並べたときの、ピースごとの (id, 横のずれ, 縦のずれ)。
    右の列は、同じ行の左のピースの出っぱりの先から PLATE_GAP あける（出っぱりの長さはピースごとにちがう）。
    ピースのあいだは、どこも PLATE_GAP 以上あく（プリントでくっつかないように）。"""
    out = []
    y = 0.0
    for r in range(0, len(ids), 2):
        row = ids[r:r + 2]
        x, h = 0.0, 0.0
        for cid in row:
            minx, miny, maxx, maxy = (shape_fn(cards_by_id[cid]) if shape_fn else outline(cards_by_id[cid], clearance)).bounds
            out.append((cid, x - minx, y - maxy))
            x += (maxx - minx) + PLATE_GAP
            h = max(h, maxy - miny)
        y -= h + PLATE_GAP
    return out
COLOR = {"value": "green", "tool": "blue", "end": "pink"}  # 本体の色。学校のプリンターにあるのは青・白・緑・ピンク（黄はない）
TEXT_COLOR = "white"  # 上の文字（6.2 mm の層から）。白は文字だけに使う
TEXT_LAYER = 31  # 文字が始まる層（0.2 mm の層で数えて。6.0 mm まで刷ったあと）

# つなぎ目だけの試し刷り（0-joint-test.stl）。型ごとに 1 行: 出っぱり 1 つと、すきま 3 とおりのくぼみ
SYMBOL = {"num": "●", "text": "▲", "list": "[■]", "tlist": "[▲]"}
TEST_CLEARANCES = (0.30, 0.35, 0.40)  # 0.35 を中心に
COUPON_D = 36.0


def _label(text, font_path: Path, cx, cy, px):
    shape, _, _ = pixel_text(text, font_path, 16)
    shape = affinity.scale(shape, px, -px, origin=(0, 0))
    minx, miny, maxx, maxy = shape.bounds
    return affinity.translate(shape, cx - (minx + maxx) / 2, cy - (miny + maxy) / 2)


def coupon(kind, font_path: Path, clearance=None):
    """試し刷り用の小片。clearance を渡さなければ出っぱり、渡せばそのすきまのくぼみ。(外形, 上の文字)"""
    def place(g, x):
        return affinity.affine_transform(g, [0, 1, -1, 0, x, COUPON_D / 2])

    if clearance is None:
        w = 18.0
        body = _fillet(box(0, 0, w, COUPON_D).union(place(tab(kind), w)), J["base"])
        body = _round(body, J["base"] + CLEARANCE + 0.25)
        text = _label(SYMBOL[kind], font_path, w / 2, COUPON_D / 2, 0.45)
    else:
        w = 36.0
        hole = place(socket([kind], clearance), 0)
        body = _round(box(0, 0, w, COUPON_D).difference(hole), J["base"] + clearance + 0.25)
        cx = (hole.intersection(box(0, 0, w, COUPON_D)).bounds[2] + w) / 2
        text = unary_union([_label(SYMBOL[kind], font_path, cx, COUPON_D * 0.68, 0.4),
                            _label(f"{clearance:.2f}"[1:], font_path, cx, COUPON_D * 0.3, 0.4)])
    return orient(body, 1.0), text


def joint_test(font_path: Path, path: Path, clearances=None):
    """0-joint-test-v2.stl: 4 行（● ▲ [■] [▲]）× 出っぱり 1 つ ＋ くぼみ 3 つ（すきま .30 / .35 / .40）。
    clearances を 1 つだけ渡すと mini（くぼみ 1 つ、小さくて早く刷れる）"""
    clearances = clearances or TEST_CLEARANCES
    tris = []
    for row, kind in enumerate(TYPES):
        x = 0.0
        y = -row * (COUPON_D + 8.0)
        for c in (None, *clearances):
            body, text = coupon(kind, font_path, c)
            minx, _, maxx, _ = body.bounds
            dx = x - minx
            for geom, z0, z1 in ((body.buffer(-FOOT, 64), 0.0, GUIDE_DEPTH), (body, GUIDE_DEPTH, H), (text, H, H + TEXT_H)):
                tris += extrude(affinity.translate(geom, dx, y), z0, z1)
            x += maxx - minx + 8.0
    xs = [v[0] for t in tris for v in t]; ys = [v[1] for t in tris for v in t]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    tris = [[(x - cx, y - cy, z) for x, y, z in t] for t in tris]
    size = (max(xs) - min(xs), max(ys) - min(ys))
    assert max(size) <= 180, size
    write_stl(path, tris, "popcorn joint test")
    return [round(v, 1) for v in size]


def plates(cards, font_path: Path, out: Path, clearance=CLEARANCE):
    """プレートごとに 1 つの STL（本体と上の文字をまとめたもの、1 色）を作る"""
    by_id = {c["id"]: c for c in cards}
    out.mkdir(parents=True, exist_ok=True)
    listed = [cid for _, ids in PLATES for cid in ids]
    assert sorted(listed) == sorted(by_id), "プレートに入っていないピースがある"
    tag = PLATE_TAG
    info = []
    for stem, cl in ((f"0-joint-test-mini-{tag}", (clearance,)), (f"0-joint-test-{tag}", None)):
        info.append({"plate": stem, "version": tag, "pieces": [], "color": COLOR["tool"], "text": TEXT_COLOR,
                     "size_mm": joint_test(font_path, out / f"{stem}.stl", cl)})
        print(stem, info[-1]["size_mm"])
    keep = {f"{stem}.stl" for stem in [i["plate"] for i in info]} | {f"{n}-{tag}.stl" for n, _ in PLATES}
    for old in out.glob("*.stl"):  # 古い版のファイルが残って、まざらないように
        if old.name not in keep:
            old.unlink()
    for name, ids in PLATES:
        colors = {COLOR[by_id[i]["kind"]] for i in ids}
        assert len(colors) == 1, f"{name}: 色のちがうピースがまざっている"
        tris = []
        placed = []
        for cid, dx, dy in plate_layout(by_id, ids, clearance):
            card = by_id[cid]
            placed.append(affinity.translate(outline(card, clearance), dx, dy))
            for geom, z0, z1, _ in parts(card, font_path, clearance):
                tris += extrude(affinity.translate(geom, dx, dy), z0, z1)
        gap = min([p.distance(q) for i, p in enumerate(placed) for q in placed[i + 1:]] or [PLATE_GAP])
        assert gap >= PLATE_GAP - 1e-6, f"{name}: ピースどうしが {gap:.2f} mm しか離れていない"
        xs = [v[0] for t in tris for v in t]; ys = [v[1] for t in tris for v in t]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        tris = [[(x - cx, y - cy, z) for x, y, z in t] for t in tris]
        size = (max(xs) - min(xs), max(ys) - min(ys))
        assert max(size) <= 180, f"{name} が 180 mm に入らない: {size}"
        stem = f"{name}-{tag}"
        write_stl(out / f"{stem}.stl", tris, f"popcorn plate {stem}")
        info.append({"plate": stem, "version": tag, "pieces": ids, "color": colors.pop(), "text": TEXT_COLOR, "size_mm": [round(v, 1) for v in size]})
        print(name, ids, info[-1]["color"], info[-1]["size_mm"])
    (out / "plates.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return info


# ---------- 古い形（すでに刷ってしまった 1-white / 2-white / 3-white）に合わせるピース ----------
#
# 古い版（コミット 68bed0f、首 8 mm・すきま 0.25 mm）の道具ピースを、2026-12-09 に刷ってしまった。
# 新しい形（-v2）とはつながらない。そこで、まだ刷っていない「値」と「Display.」だけを、古い道具ピースに合わせて作る
# （古い形の計算は puzzle_3d_legacy_shapes.py に残してある）。
# - 値: 出っぱりは古い形のまま 0.1 mm 細くする（古い道具のくぼみはすきま 0.25 で、きつかったため）
# - Display.: くぼみは古い ● の出っぱりの形（+0.35）。数で終わるお題だけ作る。入口の角は丸めず、肩を残して抜けないようにする
#   （4 種を重ねたくぼみは、● が肩に引っかかりにくくて抜けた）
# 古い道具ピースどうしは、94 組のうち 22 組（Chars・Unique の出っぱりを [▲] のくぼみへ、など）が抜ける。
# 抜けない組だけでできるお題は kit.json の legacyPuzzles。
LEGACY_THIN = 0.10  # 値の出っぱりを細くする量（片側）
LEGACY_END_CLEARANCE = 0.35  # Display. のくぼみのすきま
LEGACY_END_KINDS = ("num",)  # Display. が受けとる型。4 種を重ねると ● が肩に引っかかりにくく、抜けてしまうので、数だけ
LEGACY_TAG = "legacy"
LEGACY_PLATES = [("4-green", ["KV1", "KV2", "KV3", "KV4"]), ("5-pink", ["D"])]


def _thin_tab(shape, delta=LEGACY_THIN):
    """ふちから 1 mm 手前から外を、delta だけ細くする（出っぱり）"""
    cut = W - 1.0
    band = shape.intersection(box(cut - 1.0, -1, W + 80, D + 1)).buffer(-delta, 64).intersection(box(cut, -1, W + 80, D + 1))
    return orient(unary_union([shape.intersection(box(-1, -1, cut, D + 1)), band]), 1.0)


def _legacy_end_hole():
    import puzzle_3d_legacy_shapes as old

    # 古い道具ピースの出っぱりは、つけ根が広がって（へこんだ角の丸み）いるので、そのつけ根もふくめた形を重ねる
    tabs = [affinity.translate(old.outline({"out": k}).intersection(box(W, -50, W + 80, 100)), -W, 0) for k in LEGACY_END_KINDS]
    return unary_union(tabs).buffer(LEGACY_END_CLEARANCE, 64).union(box(-5, -5, 0.0, D + 5))


def legacy_end_outline():
    """古い ● の出っぱりを受けとる Display. の外形（くぼみの入口の角は丸めない）"""
    r = 1.6  # ピースの四すみだけ丸める
    body = box(0, 0, W, D).difference(_legacy_end_hole())
    return orient(body.intersection(box(0, 0, W, D).buffer(-r, 64).buffer(r, 64)), 1.0)


def legacy_shape(card):
    """古い道具ピースに合わせた外形。道具は古い版そのまま（刷ってしまったもの）、値は出っぱりを細く、Display. は作りなおし"""
    import puzzle_3d_legacy_shapes as old

    if card["kind"] == "end":
        return legacy_end_outline()
    shape = old.outline(card)
    return _thin_tab(shape) if card["kind"] == "value" else shape


def legacy_depth(card):
    import puzzle_3d_legacy_shapes as old

    if card["kind"] == "end":
        return _legacy_end_hole().intersection(box(0, 0, W, D)).bounds[2]
    return old.socket_depth(card) if card.get("in") else 0.0


def legacy_parts(card, font_path: Path):
    return parts(card, font_path, 0.25, shape=legacy_shape(card), depth=legacy_depth(card))


def lock_escapes(tab_shape, body, goal=3.0, dp=0.1, ddy=0.25, drot=1.0, dymax=3.0, rotmax=4):
    """はまった（ぶつからない）姿勢のどこから始めても、引く・ずらす・回すで goal mm 引けるか。
    引けたら抜ける。戻り値 (状態, 動けた最大の引き量 mm)。状態は 'holds' / 'pulls-out' / 'no'（はまらない）。
    tab_shape は出っぱり（ふち x=0 から +x へ、中心が y=D/2）、body は受ける側のピース。"""
    body = prep(body)
    t = tab_shape.buffer(-0.002, 16)
    P, Y = int(round(goal / dp)), int(round(dymax / ddy))

    def at(i, j, k):
        return affinity.translate(affinity.rotate(t, k * drot, origin=(0, D / 2)), -i * dp, j * ddy)

    cache = {}

    def free(i, j, k):
        if (i, j, k) not in cache:
            cache[(i, j, k)] = not body.intersects(at(i, j, k))
        return cache[(i, j, k)]

    seen, queue = set(), collections.deque()
    for j in range(-Y, Y + 1):
        for k in range(-rotmax, rotmax + 1):
            if free(0, j, k):
                seen.add((0, j, k))
                queue.append((0, j, k))
    if not queue:
        return "no", 0.0
    most = 0
    while queue:
        i, j, k = queue.popleft()
        most = max(most, i)
        if i >= P:
            return "pulls-out", round(most * dp, 2)
        for di, dj, dk in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            n = (i + di, j + dj, k + dk)
            if n in seen or n[0] < 0 or abs(n[1]) > Y or abs(n[2]) > rotmax:
                continue
            if free(*n):
                seen.add(n)
                queue.append(n)
    return "holds", round(most * dp, 2)


def legacy_pair(a_card, c_card):
    """古い形のピース a の出っぱりを c のくぼみに入れたときの (状態, 遊び mm)"""
    tab_shape = affinity.translate(legacy_shape(a_card).intersection(box(W + 0.002, -50, W + 80, 100)), -W, 0)
    return lock_escapes(tab_shape, legacy_shape(c_card))


def legacy_plates(cards, font_path: Path, out: Path):
    """古い道具ピースに合わせた「値」と Display. のプレート（puzzle/kit3d/legacy/）"""
    by_id = {c["id"]: c for c in cards}
    out.mkdir(parents=True, exist_ok=True)
    info = []
    for name, ids in LEGACY_PLATES:
        tris, placed = [], []
        for cid, dx, dy in plate_layout(by_id, ids, shape_fn=legacy_shape):
            placed.append(affinity.translate(legacy_shape(by_id[cid]), dx, dy))
            for geom, z0, z1, _ in legacy_parts(by_id[cid], font_path):
                tris += extrude(affinity.translate(geom, dx, dy), z0, z1)
        gap = min([p.distance(q) for i, p in enumerate(placed) for q in placed[i + 1:]] or [PLATE_GAP])
        assert gap >= PLATE_GAP - 1e-6, f"{name}: ピースどうしが {gap:.2f} mm しか離れていない"
        xs = [v[0] for t in tris for v in t]; ys = [v[1] for t in tris for v in t]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        tris = [[(x - cx, y - cy, z) for x, y, z in t] for t in tris]
        size = (max(xs) - min(xs), max(ys) - min(ys))
        assert max(size) <= 180, f"{name} が 180 mm に入らない: {size}"
        stem = f"{name}-{LEGACY_TAG}"
        write_stl(out / f"{stem}.stl", tris, f"popcorn plate {stem}")
        color = {COLOR[by_id[i]["kind"]] for i in ids}.pop()
        info.append({"plate": stem, "version": LEGACY_TAG, "pieces": ids, "color": color, "text": TEXT_COLOR,
                     "size_mm": [round(v, 1) for v in size]})
        print(stem, ids, color, info[-1]["size_mm"])
    for old in out.glob("*.stl"):
        if old.stem not in {i["plate"] for i in info}:
            old.unlink()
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
    ap.add_argument("--legacy", action="store_true",
                    help="すでに刷った古い形の道具ピース（1-white など）に合わせた、値と Display. のプレートを legacy/ に作る")
    ap.add_argument("--qr-sheet", action="store_true",
                    help="QR シール（qr-sheet.pdf / .png）だけを作り直す")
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
    if args.qr_sheet:
        qr_sheet(cards, prefix, font, args.out.parent / "qr-sheet.png")
        return
    if args.plates:
        plates(cards, font, args.out.parent / "plates", args.clearance)
        return
    if args.legacy:
        legacy_plates(cards, font, args.out.parent / "legacy")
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
