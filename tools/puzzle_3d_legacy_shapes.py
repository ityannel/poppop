"""古い版（コミット 68bed0f）のピースの外形。2026-12-09 に刷ってしまった 1-white / 2-white / 3-white と同じ形。

新しい形（-v2）とはつながらない。ただ、すでに刷った道具ピースを使いたいときに、まだ刷っていない「値」と Display. を
その形に合わせて作れるよう、当時の寸法と計算をそのまま残している（build_puzzle_3d.py の --legacy が使う）。
puzzle/kit3d/stl の 68bed0f 版の STL と、断面が一致することをテストで確かめている。
"""

from __future__ import annotations

from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

W, D = 64.0, 44.0
CLEARANCE = 0.25
J = dict(
    neck_w=8.0, list_neck=4.5, one_neck=6.0, r=7.5,
    tw=18.0, th=18.0, bw=26.0, bh=5.0, rw=14.0, rh=5.0, sb=9.0, sh=13.0,
    round=2.0, fillet=2.0,
)
TYPES = ("num", "text", "list", "tlist")


def _round(g, r):
    return g.buffer(-r, 64).buffer(r, 64)


def _fillet(g, r):
    return g.buffer(r, 64).buffer(-r, 64)


def head(kind):
    r = J["round"]
    if kind == "num":
        return Point(0, J["one_neck"] + J["r"]).buffer(J["r"], 128)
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


def tab(kind):
    neck = J["one_neck"] + 3.0 if kind in ("num", "text") else J["list_neck"] + 2.0
    shape = unary_union([box(-J["neck_w"] / 2, -5.0, J["neck_w"] / 2, neck), head(kind)])
    shape = _round(_fillet(shape, J["fillet"]), J["round"])
    return shape.intersection(box(-40, -0.01, 40, 60))


def socket(kinds, clearance=CLEARANCE):
    return unary_union([tab(k) for k in kinds]).buffer(clearance, 64).union(box(-30, -5, 30, 0))


def place(shape, edge_x):
    return affinity.affine_transform(shape, [0, 1, -1, 0, edge_x, D / 2])


def outline(card, clearance=CLEARANCE):
    body = box(0, 0, W, D)
    if card.get("out"):
        body = _fillet(body.union(place(tab(card["out"]), W)), J["fillet"])
    if card.get("in"):
        body = body.difference(place(socket(card["in"], clearance), 0))
    body = _round(body, J["fillet"] + clearance + 0.25)
    return orient(body, 1.0)


def socket_depth(card, clearance=CLEARANCE):
    if not card.get("in"):
        return 0.0
    return place(socket(card["in"], clearance), 0).intersection(box(0, 0, W, D)).bounds[2]
