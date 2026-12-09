"""ビー玉コースの試し刷り用の 1 ピース（直線コース）を作る。

    python tools/build_marble_test.py
puzzle/marble/marble-straight-test.stl を書く。玉は直径 12 mm（ガラス玉 12 mm か、木のビーズ）を想定。
溝の幅は 玉 + 2 mm、傾きは 4°。両はしは開いていて、同じピースをつなぐと続く（つなぎ目は試し刷りのあとで決める）。
"""
from __future__ import annotations

import math
from pathlib import Path

import build_puzzle_3d as b

BALL = 12.0
CH = BALL + 2.0  # 溝の幅
SLOPE = 4.0  # 度
RAIL_W = 6.0
L = b.W  # 長さ 64 mm
WALL_H = 22.0
FLOOR0 = 3.0  # 低い側の床の厚み


def box(x0, x1, y0, y1, z0, z1):
    v = lambda x, y, z: (x, y, z)  # noqa: E731
    p = [v(x0, y0, z0), v(x1, y0, z0), v(x1, y1, z0), v(x0, y1, z0), v(x0, y0, z1), v(x1, y0, z1), v(x1, y1, z1), v(x0, y1, z1)]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    t = []
    for a, c, d, e in quads:
        t += [(p[a], p[c], p[d]), (p[a], p[d], p[e])]
    return t


def wedge(x0, x1, y0, y1, z_lo, z_hi):
    """x0 で床の上面が z_hi、x1 で z_lo になる楔（y0〜y1 に押し出し）"""
    p = {k: (x, y, z) for k, (x, y, z) in {
        "a0": (x0, y0, 0), "a1": (x0, y1, 0), "b0": (x1, y0, 0), "b1": (x1, y1, 0),
        "c0": (x1, y0, z_lo), "c1": (x1, y1, z_lo), "d0": (x0, y0, z_hi), "d1": (x0, y1, z_hi)}.items()}
    f = [("a0", "b0", "c0", "d0"), ("a1", "d1", "c1", "b1"), ("a0", "a1", "b1", "b0"),
         ("a0", "d0", "d1", "a1"), ("b0", "b1", "c1", "c0"), ("d0", "c0", "c1", "d1")]
    t = []
    for a, c, d, e in f:
        t += [(p[a], p[c], p[d]), (p[a], p[d], p[e])]
    return t


def main():
    out = Path(__file__).resolve().parents[1] / "puzzle" / "marble"
    out.mkdir(parents=True, exist_ok=True)
    drop = L * math.tan(math.radians(SLOPE))
    y0 = RAIL_W
    y1 = y0 + CH
    D = y1 + RAIL_W
    tris = []
    tris += box(0, L, 0, RAIL_W, 0, WALL_H)  # 手前のかべ
    tris += box(0, L, y1, D, 0, WALL_H)  # 奥のかべ
    tris += wedge(0, L, y0, y1, FLOOR0, FLOOR0 + drop)  # 傾いた床（x=0 が高い）
    path = out / "marble-straight-test.stl"
    b.write_stl(path, tris, "marble straight test")
    print(path, f"長さ {L} 幅 {D} 高さ {WALL_H} 落差 {drop:.1f} mm")


if __name__ == "__main__":
    main()
