"""出来上がった STL を、プリンターで刷ったときのことまで考えて、厳密に確かめる。

--check（build_puzzle_3d.py）は「型の形」だけを見る。こちらは、書き出した STL そのものの断面（z=3 mm）から多角形を取りだして、
実際のピース 2 枚の組ごとに調べる。FDM は、外側が少しふくらんだり（g > 0）、細ったり（g < 0）する。g = -0.1 / 0 / +0.1 mm で:

1. STL の断面が、計算した外形と同じか
2. はまる組は、出っぱりもピースも g ふくらんでも、そのまま入るか（入る限界の g も出す）
3. まちがった組は、ふちからどこまで近づけるか（1.5 mm 以上あいたままなら、はまらない）
4. はまった組は、引いて・ずらして・回して動かしても抜けないか（3 mm まで引けなければ、くびれで引っかかっている）と、遊びの大きさ（0.75 mm まで）
5. プレートの上で、ピースとピースが PLATE_GAP 以上離れているか、180 mm に入るか

    pip install trimesh scipy networkx rtree shapely numpy
    python tools/check_puzzle_3d.py            # 数分かかる
"""

from __future__ import annotations

import collections
import itertools
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from shapely import affinity
from shapely.geometry import box
from shapely.prepared import prep
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_puzzle_3d as b  # noqa: E402

STL = b.OUT
PLATES = b.OUT.parent / "plates"
W, D = b.W, b.D
SWELL = (-0.10, 0.0, 0.10)
MIN_SEAT_GAP = 1.5
MAX_PLAY = b.MAX_PLAY
cards = json.loads(b.KIT.read_text(encoding="utf-8"))["cards"]


def slice_poly(path, z=3.0):
    import trimesh

    m = trimesh.load(path)
    sec = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    p2, _ = sec.to_planar(to_2D=np.eye(4))
    return unary_union(p2.polygons_full), m


_POLY = {}


def poly(cid):
    if cid not in _POLY:
        _POLY[cid] = slice_poly(STL / f"{cid}.stl")[0]
    return _POLY[cid]


def tab_poly(cid):
    # STL は float32 なので、ふちから 0.002 mm 外から先を出っぱりとする（ふちの細い切れはしを拾わないように）
    t = poly(cid).intersection(box(W + 0.002, -50, W + 60, 100))
    return affinity.translate(t, -W, 0)


def grown(a_id, c_id, g):
    t, body = tab_poly(a_id), poly(c_id)
    if g:
        t, body = t.buffer(g, 32), body.buffer(g, 32)
    return t, body


def overlap(a, c, g=0.0, dy=0.0, rot=0.0):
    t, body = grown(a, c, g)
    t = affinity.translate(affinity.rotate(t, rot, origin=(0, D / 2)), 0, dy)
    return t.intersection(body).area


def fit_margin(args):
    """はまる組が、そのまま（ぴったり）入る g の限界"""
    a, c = args
    lim = None
    for g in np.arange(0, 0.30, 0.01):
        if overlap(a, c, g) < 1e-3:
            lim = round(float(g), 2)
        else:
            break
    return a, c, lim


def prep_pair(a_id, c_id, g):
    t, body = grown(a_id, c_id, g)
    return t.buffer(-0.002, 16), prep(body)


def pose(t, p, dy, rot):
    return affinity.translate(affinity.rotate(t, rot, origin=(0, D / 2)), -p, dy)


def seat_gap(a_id, c_id, g):
    """まちがった組。ふちから離れたままの距離（mm）。入るなら 0"""
    t, body = prep_pair(a_id, c_id, g)
    for p in np.arange(0, 12.01, 0.1):
        for rot in (0, -2, 2, -4, 4):
            for dy in np.arange(-6, 6.01, 0.25):
                if not body.intersects(pose(t, p, dy, rot)):
                    return round(float(p), 1)
    return 12.0


def lock(a_id, c_id, g, goal=3.0, dp=0.05, ddy=0.1, drot=1.0, dymax=3.0, rotmax=5):
    """はまった姿勢のどこから始めても、引く・ずらす・回すで p=goal まで行けるか（行けたら抜ける）。(抜ける?, 動ける最大の p)"""
    t, body = prep_pair(a_id, c_id, g)
    P, Y, R = int(round(goal / dp)), int(round(dymax / ddy)), int(round(rotmax / drot))
    cache = {}

    def free(i, j, k):
        key = (i, j, k)
        if key not in cache:
            cache[key] = not body.intersects(pose(t, i * dp, j * ddy, k * drot))
        return cache[key]

    seen, q = set(), collections.deque()
    for j in range(-Y, Y + 1):
        for k in range(-R, R + 1):
            if free(0, j, k):
                seen.add((0, j, k))
                q.append((0, j, k))
    if not q:
        return None, 0.0  # はまらない
    maxp = 0
    while q:
        i, j, k = q.popleft()
        maxp = max(maxp, i)
        if i >= P:
            return True, round(maxp * dp, 2)
        for di, dj, dk in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            n = (i + di, j + dj, k + dk)
            if n in seen or n[0] < 0 or abs(n[1]) > Y or abs(n[2]) > R:
                continue
            if free(*n):
                seen.add(n)
                q.append(n)
    return False, round(maxp * dp, 2)


def job(args):
    kind, a, c, g = args
    return (kind, a, c, g, seat_gap(a, c, g)) if kind == "seat" else (kind, a, c, g, *lock(a, c, g))


def check_stl_matches_model():
    worst = 0.0
    for c in cards:
        worst = max(worst, poly(c["id"]).symmetric_difference(b.outline(c)).area)
    print(f"1. STL の断面と計算した外形のちがい（最大）: {worst:.4f} mm²")
    return worst < 0.01


def check_plates():
    import trimesh

    ok = True
    info = json.loads((PLATES / "plates.json").read_text(encoding="utf-8"))
    print("5. プレート")
    for p in info:
        pl, m = slice_poly(PLATES / f"{p['plate']}.stl")
        parts = list(pl.geoms) if hasattr(pl, "geoms") else [pl]
        gap = min([x.distance(y) for x, y in itertools.combinations(parts, 2)] or [99.0])
        ext = max(m.extents[:2])
        good = gap >= b.PLATE_GAP - 0.01 and ext <= 180
        ok &= good
        print(f"   {p['plate']:13s} ピース間の最小のすきま {gap:5.2f} mm  大きさ {ext:5.1f} mm  {'OK' if good else 'NG'}")
    return ok


def main():
    ok = check_stl_matches_model()
    reps, socks = {}, {}
    for c in cards:
        if c.get("out"):
            reps.setdefault(c["out"], c["id"])
        if c.get("in"):
            socks.setdefault(tuple(c["in"]), c["id"])
    fits = [(a["id"], c["id"]) for a in cards if a.get("out") for c in cards if c.get("in") and a["out"] in c["in"]]
    jobs = [("seat" if t not in ks else "lock", aid, cid, g)
            for g in SWELL for ks, cid in socks.items() for t, aid in reps.items()]
    with Pool() as pool:
        margins = pool.map(fit_margin, fits)
        res = pool.map(job, jobs, chunksize=1)
    lim = min(m[2] for m in margins if m[2] is not None)
    bad = [m for m in margins if m[2] is None]
    print(f"2. はまる {len(fits)} 組（実際のピース 2 枚）: ぴったり合わせたとき、出っぱりもピースも {lim:.2f} mm ふくらむまで入る "
          f"（すきま {b.CLEARANCE} → 片側 {b.CLEARANCE - 2 * lim:.2f} mm 残る）  入らない組 {len(bad)}")
    ok &= not bad and lim >= 0.10
    print(f"3. まちがった組: ふちから離れたままの距離（{MIN_SEAT_GAP} mm 以上あいたままなら、はまらない）")
    for g in SWELL:
        r = [x for x in res if x[0] == "seat" and x[3] == g]
        m = min(r, key=lambda x: x[4])
        ok &= m[4] >= MIN_SEAT_GAP
        print(f"   g={g:+.2f}: 最小 {m[4]} mm（{m[1]} → {m[2]}、{len(r)} 組）")
    print(f"4. はまった組: 引いて・ずらして・回しても抜けないか。遊びは {MAX_PLAY} mm まで")
    for g in SWELL:
        r = [x for x in res if x[0] == "lock" and x[3] == g]
        esc = [x for x in r if x[4] is True]
        nofit = [x for x in r if x[4] is None]
        m = max(r, key=lambda x: x[5])
        ok &= not esc and not nofit and m[5] <= MAX_PLAY + 1e-9
        print(f"   g={g:+.2f}: {len(r)} 組、抜ける {len(esc)}、はまらない {len(nofit)}、最大の遊び {m[5]} mm（{m[1]} → {m[2]}）")
    ok &= check_plates()
    print("全部 OK" if ok else "NG があります")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
