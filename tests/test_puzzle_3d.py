"""3D プリント用ピース（puzzle/kit3d）の型の決まりとお題を、いまの PopCorn で確かめる。

ピースのつなぎ目の形は PopCorn の型（● 数、▲ 文字、[■] 数のリスト、[▲] 文字のリスト）。
形がはまる並べ方は、どれもエラーなしで動き、お題の答えはその中で 1 つだけになっていること。
"""

import itertools
import json
from pathlib import Path

import pytest

from popcorn_lang.cli import main

ROOT = Path(__file__).resolve().parents[1]
KIT = json.loads((ROOT / "puzzle" / "kit3d" / "kit.json").read_text(encoding="utf-8"))
DATA = json.loads((ROOT / "puzzle" / "puzzle-data.json").read_text(encoding="utf-8"))
CARDS = {c["id"]: c for c in KIT["cards"]}
TYPES = set(KIT["types"])


def run(tmp_path, capsys, source):
    script = tmp_path / "p.pop"
    script.write_text(source + "\n", encoding="utf-8")
    code = main([str(script)])
    return code, capsys.readouterr().out.rstrip("\n")


def fits(ids):
    """形がはまる並びか（値 → 道具 … → おわり、となりどうしの型が合う）。"""
    kind = CARDS[ids[0]]["out"]
    for i in ids[1:]:
        if kind not in CARDS[i]["in"]:
            return False
        kind = CARDS[i].get("out")
    return True


def test_kit_cards_are_well_formed():
    assert len(CARDS) == len(KIT["cards"])
    paper = {c["id"]: c for c in DATA["cards"]}
    for card in KIT["cards"]:
        assert card["code"] and card["label"]
        assert len(DATA["qrPrefix"] + card["id"]) <= 24
        if card["kind"] == "value":
            assert card["out"] in TYPES and "in" not in card
        elif card["kind"] == "tool":
            assert card["code"].startswith(">> ")
            assert card["out"] in TYPES and set(card["in"]) <= TYPES and card["in"]
        else:
            assert card["kind"] == "end" and set(card["in"]) == TYPES and "out" not in card
        # 紙のカードと同じ ID なら同じコード（QR が同じなので）
        if card["id"] in paper:
            assert paper[card["id"]]["code"] == card["code"]
    assert (ROOT / "read" / "read.js").read_text(encoding="utf-8").count("../puzzle/kit3d/kit.json") == 1


@pytest.mark.parametrize("card", [c for c in KIT["cards"] if c["kind"] != "end"], ids=lambda c: c["id"])
def test_shape_matches_what_popcorn_really_returns(tmp_path, capsys, monkeypatch, card):
    # Input のピースは、来た人が入れた文字を返す
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO("popcorn\n"))
    # 出口の形どおりの値が出てくるか。例の値を入口に入れて、出てきたものの形を見る。
    # （Display は "12" も 12 も 12 と出すので、文字は「リストでない」ことだけ見る。
    #   "pop" >> Num のように中身しだいで止まる場合は、形では防げない）
    examples = {"num": "12", "text": '"12"', "list": "[3, 1, 2]", "tlist": '["1", "2", "1"]'}
    looks = {
        "num": lambda o: o.lstrip("-").replace(".", "", 1).isdigit(),
        "list": lambda o: o.startswith("[") and '"' not in o,
        "tlist": lambda o: o.startswith('["') or o == "[]",
    }
    looks["text"] = lambda o: not o.startswith("[")
    sources = [card["code"]] if card["kind"] == "value" else [examples[k] + " " + card["code"] for k in card["in"]]
    for src in sources:
        code, out = run(tmp_path, capsys, src + " >> Display.")
        assert code == 0, src
        assert looks[card["out"]](out), (src, out)


@pytest.mark.parametrize("puzzle", KIT["puzzles"], ids=lambda p: p["id"])
def test_puzzle_has_one_answer_among_shapes_that_fit(tmp_path, capsys, puzzle):
    answer = puzzle["answer"]
    assert answer[0] == puzzle["value"] and answer[-1] == "D"
    assert set(answer[1:-1]) <= set(puzzle["tools"])
    assert fits(answer)
    hits = []
    sizes = [len(puzzle["tools"])] if puzzle.get("useAll") else range(1, len(puzzle["tools"]) + 1)
    for n in sizes:
        for perm in itertools.permutations(puzzle["tools"], n):
            ids = [puzzle["value"], *perm, "D"]
            if not fits(ids):
                continue
            src = " ".join(CARDS[i]["code"] for i in ids)
            code, out = run(tmp_path, capsys, src)
            assert code == 0, f"形ははまるのに動かない: {src}"
            if out == puzzle["output"]:
                hits.append(ids)
    assert hits == [answer]


def test_every_kit_card_has_a_model():
    stl = ROOT / "puzzle" / "kit3d" / "stl"
    for card in KIT["cards"]:
        data = (stl / f"{card['id']}.stl").read_bytes()
        n = int.from_bytes(data[80:84], "little")
        assert n > 100 and len(data) == 84 + 50 * n
    assert (ROOT / "puzzle" / "kit3d" / "qr-sheet.png").exists()


def test_sticker_fits_on_the_flat_back_of_every_piece():
    # QR はシールで貼る。シール（32 mm 角）の位置の L 字の溝が、くぼみとぶつからずピースの中に入る
    import sys

    pytest.importorskip("shapely")

    sys.path.insert(0, str(ROOT / "tools"))
    import build_puzzle_3d as b

    assert (ROOT / "puzzle" / "kit3d" / "qr-sheet.pdf").exists()
    for card in KIT["cards"]:
        sd = b.socket_depth(card)
        cx = (sd + b.W) / 2 if card.get("in") else b.W / 2
        assert b.outline(card).contains(b.sticker_guides(cx, b.D / 2))
        assert cx - b.STICKER / 2 > sd + 1.0


def test_plates_hold_every_piece_once_in_one_color():
    info = json.loads((ROOT / "puzzle" / "kit3d" / "plates" / "plates.json").read_text(encoding="utf-8"))
    ids = [cid for p in info for cid in p["pieces"]]
    assert sorted(ids) == sorted(c["id"] for c in KIT["cards"])
    for p in info:
        assert max(p["size_mm"]) <= 180
        # 学校のプリンターにあるのは青・白・緑・ピンク（黄はない）。白は上の文字だけに使う
        assert p["color"] in ("blue", "green", "pink")
        assert p["text"] == "white"
        data = (ROOT / "puzzle" / "kit3d" / "plates" / f"{p['plate']}.stl").read_bytes()
        n = int.from_bytes(data[80:84], "little")
        assert n > 100 and len(data) == 84 + 50 * n


def test_qr_is_not_micro_qr():
    # /read の jsQR は Micro QR を読めない
    src = (ROOT / "tools" / "build_puzzle_3d.py").read_text()
    assert src.count("segno.make(") == src.count("micro=False")


def test_wrong_shapes_do_not_fit():
    pytest.importorskip("shapely")
    import sys

    sys.path.insert(0, str(ROOT / "tools"))
    import build_puzzle_3d as b

    # 受けとれる型はそのまま入り、受けとれない型は、どう動かしても 1.5 mm 以上はみ出す
    for kinds in {tuple(c["in"]) for c in KIT["cards"] if c.get("in")}:
        sock = b.socket(kinds)
        for k in b.TYPES:
            if k in kinds:
                assert b.tab(k).difference(sock).area < 1e-3, (kinds, k)
            else:
                assert b.protrude(b.tab(k), sock) >= 1.5, (kinds, k)


def test_joints_have_no_thin_parts():
    # 出っぱりは、直径 4 mm の円が入らないほど細いところがない（ノズル 0.4 mm で 10 本ぶん）。
    # ピースのふちにつながるところ（y < 1）は除く
    pytest.importorskip("shapely")
    import sys

    from shapely.geometry import box

    sys.path.insert(0, str(ROOT / "tools"))
    import build_puzzle_3d as b

    for k in b.TYPES:
        t = b.tab(k)
        thin = t.difference(t.buffer(-1.99, 64).buffer(1.99, 64)).intersection(box(-30, 1, 30, 40))
        assert thin.buffer(-0.1).is_empty, (k, thin.area)  # 計算の誤差の細い帯だけは残る


def test_joined_pieces_do_not_pull_apart():
    # パズルは最後に裏返して QR を読むので、ジグソーパズルのように首のくびれで引っかかって抜けないこと。
    # 受けとれる型ごとに: 引っぱると肩に 1.5 mm 以上かかり（横にずらしても、少し回しても）、
    # 肩に当たるまでの遊びは 0.75 mm まで
    pytest.importorskip("shapely")
    import sys

    sys.path.insert(0, str(ROOT / "tools"))
    import build_puzzle_3d as b

    assert b.CLEARANCE == 0.35  # 2 回めの試し刷りでちょうどよかったすきま
    for kinds in sorted({tuple(c["in"]) for c in KIT["cards"] if c.get("in")}):
        card = {"in": list(kinds)}
        for k in kinds:
            assert b.hold(card, k) >= 1.5, (kinds, k)
            assert b.play(card, k) <= b.MAX_PLAY, (kinds, k)


def test_plates_and_docs_have_no_yellow():
    # 黄のフィラメントはないので、プレートにも刷り方にも黄を使わない
    kit3d = ROOT / "puzzle" / "kit3d"
    assert not list((kit3d / "plates").glob("*yellow*"))
    for path in (kit3d / "plates" / "PRINT.md", kit3d / "README.md", kit3d / "plates" / "plates.json"):
        text = path.read_text(encoding="utf-8")
        assert "黄" not in text and "yellow" not in text, path


def test_there_is_an_input_piece():
    # 値のピースには、来た人が文字を入れる Input もある（/read が入力らんを出す）
    inputs = [c for c in KIT["cards"] if c["kind"] == "value" and "Input" in c["code"]]
    assert len(inputs) == 1 and inputs[0]["out"] == "text"
    read_js = (ROOT / "read" / "read.js").read_text(encoding="utf-8")
    assert 'm.type === "input"' in read_js and "input-result" in read_js
    assert 'id="sheetInput"' in (ROOT / "read" / "index.html").read_text(encoding="utf-8")


def test_pieces_on_a_plate_stay_apart():
    # プレートの上で、ピースとピースは（出っぱりの先もふくめて）PLATE_GAP 以上はなれている。
    # 近すぎるとプリントでくっついて、はがせなくなる
    pytest.importorskip("shapely")
    import sys

    from shapely import affinity

    sys.path.insert(0, str(ROOT / "tools"))
    import build_puzzle_3d as b

    for name, ids in b.PLATES:
        placed = [affinity.translate(b.outline(CARDS[cid]), dx, dy) for cid, dx, dy in b.plate_layout(CARDS, ids)]
        for i, p in enumerate(placed):
            for q in placed[i + 1:]:
                assert p.distance(q) >= b.PLATE_GAP - 1e-6, (name, p.distance(q))


def test_plate_files_all_carry_the_current_version():
    # 古い版のプレート（つなぎ目の形がちがう）を新しいピースとまぜて刷らないように、
    # プレートのファイル名には版（-v2 など）がつき、plates/ には今の版のファイルしかない
    sys_path = ROOT / "tools"
    import sys

    sys.path.insert(0, str(sys_path))
    pytest.importorskip("shapely")
    import build_puzzle_3d as b

    folder = ROOT / "puzzle" / "kit3d" / "plates"
    info = json.loads((folder / "plates.json").read_text(encoding="utf-8"))
    names = {p["plate"] for p in info}
    assert all(n.endswith("-" + b.PLATE_TAG) for n in names)
    assert {f.stem for f in folder.glob("*.stl")} == names
    assert (folder / "PRINT.md").read_text(encoding="utf-8").count("-" + b.PLATE_TAG + ".stl") >= 7


# ---------- 古い形の道具ピース（すでに刷ってしまった 1-white / 2-white / 3-white）を使うための確認 ----------

LEGACY = KIT["legacyPuzzles"]
LEGACY_CARDS = {k: dict(v) for k, v in CARDS.items()}
LEGACY_CARDS["D"]["in"] = KIT["legacy"]["endAccepts"]  # 古い形に合わせた Display. は数だけ受けとる


def _legacy_build():
    import sys

    pytest.importorskip("shapely")
    sys.path.insert(0, str(ROOT / "tools"))
    import build_puzzle_3d as b

    return b


def test_legacy_shapes_are_what_was_printed():
    # 刷ってしまった古い版（68bed0f の STL）の道具ピースの面積。形をうっかり変えていないか（誤差 0.5 mm² まで）
    b = _legacy_build()
    printed = {"KT1": 2766.6, "KT3": 2766.0, "KT5": 2695.6, "KT7": 2742.2, "KT8": 2688.1, "KT11": 2726.4, "KT13": 2726.4}
    for cid, area in printed.items():
        assert abs(b.legacy_shape(CARDS[cid]).area - area) < 0.5, cid
    # 値は古い形から出っぱりだけ 0.1 mm 細い。ピースの本体（左のふちの側）は同じ
    assert abs(b.legacy_shape(CARDS["KV1"]).area - 3039.5) < 40


@pytest.mark.parametrize("puzzle", LEGACY, ids=lambda p: p["id"])
def test_legacy_puzzle_has_one_answer(tmp_path, capsys, puzzle):
    def fits_legacy(ids):
        kind = LEGACY_CARDS[ids[0]]["out"]
        for i in ids[1:]:
            if kind not in LEGACY_CARDS[i]["in"]:
                return False
            kind = LEGACY_CARDS[i].get("out")
        return True

    answer = puzzle["answer"]
    assert answer[0] == puzzle["value"] and answer[-1] == "D"
    assert set(answer[1:-1]) <= set(puzzle["tools"]) and fits_legacy(answer)
    hits = []
    for n in range(1, len(puzzle["tools"]) + 1):
        for perm in itertools.permutations(puzzle["tools"], n):
            ids = [puzzle["value"], *perm, "D"]
            if not fits_legacy(ids):
                continue
            src = " ".join(CARDS[i]["code"] for i in ids)
            code, out = run(tmp_path, capsys, src)
            assert code == 0, f"形ははまるのに動かない: {src}"
            if out == puzzle["output"]:
                hits.append(ids)
    assert hits == [answer]


@pytest.mark.parametrize("puzzle", LEGACY, ids=lambda p: p["id"])
def test_legacy_answer_joints_do_not_pull_apart(puzzle):
    # 答えのつなぎ目は、どれも抜けない（古い道具ピースどうしで抜ける組は、お題に使わない）
    b = _legacy_build()
    answer = puzzle["answer"]
    for a, c in zip(answer, answer[1:]):
        status, play = b.legacy_pair(CARDS[a], LEGACY_CARDS[c])
        assert status == "holds", (a, c, status)
        assert play <= 1.5, (a, c, play)  # 古い [■] どうしは 1.0 mm くらい動く。Display. は 0.5 mm くらい


def test_legacy_value_and_end_pieces_have_room():
    # まだ刷っていない値と Display. は、古い道具ピース（すきま 0.25、きつい）とぴったりにならないよう、
    # 出っぱり・ピースがそれぞれ 0.15 mm ふくらんでも入る
    b = _legacy_build()
    from shapely.geometry import box

    def margin(a, c):
        t = b.legacy_shape(CARDS[a]).intersection(box(b.W + 0.002, -50, b.W + 80, 100))
        from shapely import affinity

        t = affinity.translate(t, -b.W, 0)
        body = b.legacy_shape(CARDS[c])
        return t.buffer(0.15, 32).intersection(body.buffer(0.15, 32)).area

    for p in LEGACY:
        ans = p["answer"]
        for a, c in zip(ans, ans[1:]):
            if a.startswith("KV") or c == "D":
                assert margin(a, c) < 1e-3, (a, c)


def test_legacy_plates_and_sticker():
    b = _legacy_build()
    info = json.loads((ROOT / "puzzle" / "kit3d" / "legacy" / "plates.json").read_text(encoding="utf-8"))
    assert {p["plate"] for p in info} == {f"{n}-{b.LEGACY_TAG}" for n, _ in b.LEGACY_PLATES}
    for p in info:
        assert (ROOT / "puzzle" / "kit3d" / "legacy" / f"{p['plate']}.stl").exists()
        assert p["color"] in ("green", "pink") and max(p["size_mm"]) <= 180
    for cid in ("KV1", "KV2", "KV3", "KV4", "D"):
        card = CARDS[cid]
        sd = b.legacy_depth(card)
        cx = (sd + b.W) / 2 if sd else b.W / 2
        assert b.legacy_shape(card).contains(b.sticker_guides(cx, b.D / 2)), cid
        assert cx - b.STICKER / 2 > sd + 1.0, cid
