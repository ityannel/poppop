"""スキャン・パズル（puzzle/）のカードとお題が、いまの PopCorn で本当に解けるかを確かめる。"""

import json
import re
from pathlib import Path

import pytest

from popcorn_lang.cli import main


ROOT = Path(__file__).resolve().parents[1]
PUZZLE = ROOT / "puzzle"
DATA = json.loads((PUZZLE / "puzzle-data.json").read_text(encoding="utf-8"))
CARDS = {card["id"]: card for card in DATA["cards"]}


def run(tmp_path, capsys, source):
    script = tmp_path / "p.pop"
    script.write_text(source + "\n", encoding="utf-8")
    code = main([str(script)])
    return code, capsys.readouterr().out.rstrip("\n")


def source_of(ids):
    # puzzle.js の sourceOf と同じつなぎ方
    return " ".join(CARDS[i]["code"] for i in ids)


def test_cards_are_well_formed():
    assert len(CARDS) == len(DATA["cards"]), "カードの番号が重なっています"
    assert {card["kind"] for card in DATA["cards"]} <= {"value", "tool", "end"}
    for card in DATA["cards"]:
        assert card["code"] and card["label"]
        if card["kind"] == "tool":
            assert card["code"].startswith(">> ")
        if card["kind"] == "end":
            assert card["code"].endswith(".")
        # QR は短いほど小さく印刷しても読みやすい
        assert len(DATA["qrPrefix"] + card["id"]) <= 24


def test_levels_have_unique_ids_and_outputs():
    ids = [level["id"] for level in DATA["levels"]]
    outputs = [level["output"] for level in DATA["levels"]]
    assert len(ids) == len(set(ids))
    assert len(outputs) == len(set(outputs))


@pytest.mark.parametrize("level", DATA["levels"], ids=lambda lv: lv["id"])
def test_level_answer_follows_the_card_rules(level):
    answer = level["answer"]
    assert all(i in CARDS for i in answer)
    assert len(answer) == len(set(answer)), "同じカードは 1 枚しかありません"
    kinds = [CARDS[i]["kind"] for i in answer]
    assert kinds[0] == "value"
    assert kinds[-1] == "end"
    assert all(kind == "tool" for kind in kinds[1:-1])
    assert level["title"] and level["hint"]


@pytest.mark.parametrize("level", DATA["levels"], ids=lambda lv: lv["id"])
def test_level_answer_prints_the_goal(tmp_path, capsys, level):
    assert run(tmp_path, capsys, source_of(level["answer"])) == (0, level["output"])


def test_pages_point_at_existing_files():
    page = (PUZZLE / "index.html").read_text(encoding="utf-8")
    for src in ["vendor/jsQR.js", "../popcorn-localization.js", "puzzle.js", "puzzle.css"]:
        assert src in page
        assert (PUZZLE / src).resolve().exists(), src
    cards = (PUZZLE / "cards.html").read_text(encoding="utf-8")
    for src in ["vendor/qrcode.js", "cards.js"]:
        assert src in cards
        assert (PUZZLE / src).exists(), src
    script = (PUZZLE / "puzzle.js").read_text(encoding="utf-8")
    assert '"../playground-worker.js"' in script
    assert (ROOT / "playground-worker.js").exists()


def test_pages_deploy_includes_the_puzzle():
    workflow = (ROOT / ".github" / "workflows" / "playground-pages.yml").read_text(encoding="utf-8")
    assert '"puzzle/**"' in workflow
    assert "puzzle" in workflow.split("cp -r", 1)[1].splitlines()[0]


def test_every_card_has_a_sticker():
    # シールは tools/build_puzzle_stickers.py で作る。カードを足したら作り直す
    stickers = PUZZLE / "stickers"
    cut = (stickers / "cut.svg").read_text(encoding="utf-8")
    for card in DATA["cards"]:
        # 表のシールと、裏に貼る QR のシール
        for png in (stickers / f"{card['id']}.png", stickers / "back" / f"{card['id']}.png"):
            assert png.exists(), f"{png} がありません"
            # PNG の幅と高さ（IHDR）。79mm × 84mm を 400dpi で
            head = png.read_bytes()[:24]
            assert (int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")) == (1244, 1323)
        assert f'id="{card["id"]}"' in cut


def test_reader_page_points_at_existing_files():
    read = ROOT / "read"
    page = (read / "index.html").read_text(encoding="utf-8")
    for src in ["../puzzle/vendor/jsQR.js", "../popcorn-localization.js", "read.js", "read.css", "../lp/img/popcorn-logo.webp"]:
        assert src in page
        assert (read / src).resolve().exists(), src
    script = (read / "read.js").read_text(encoding="utf-8")
    for src in ['"../playground-worker.js"', '"../puzzle/puzzle-data.json"']:
        assert src in script
        assert (read / src.strip('"')).resolve().exists(), src
    workflow = (ROOT / ".github" / "workflows" / "playground-pages.yml").read_text(encoding="utf-8")
    assert '"read/**"' in workflow
    assert "read" in workflow.split("cp -r", 1)[1].splitlines()[0].split()
    redirects = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))["redirects"]
    assert {"source": "/read", "destination": "/read/", "permanent": True} in redirects


def test_reader_hides_hidden_elements():
    # .sheet などは display を指定している。[hidden] を上書きしないと、
    # 実行していないのに結果の画面（うごいた！）が最初から見えてしまう
    css = (ROOT / "read" / "read.css").read_text(encoding="utf-8")
    assert re.search(r"\[hidden\]\s*\{\s*display:\s*none\s*!important", css)
    html = (ROOT / "read" / "index.html").read_text(encoding="utf-8")
    assert re.search(r'<section class="sheet" id="sheet" hidden', html)
    assert "うごいた" not in html


def test_reader_uses_intro_site_look():
    # /read は紹介サイト（lp/lp.css のピクセル版）と同じフォントと色にそろえる
    lp = (ROOT / "lp" / "lp.css").read_text(encoding="utf-8")
    css = (ROOT / "read" / "read.css").read_text(encoding="utf-8")
    html = (ROOT / "read" / "index.html").read_text(encoding="utf-8")
    assert "family=DotGothic16" in html and "Silkscreen" in html
    assert '"DotGothic16"' in css
    for name in ("--ink", "--cream", "--blue", "--yellow", "--pink"):
        site = re.search(rf"{name}:\s*(#[0-9a-f]+)", lp).group(1)
        assert re.search(rf"{name}:\s*{site}", css), name
    assert "border-radius: 0 !important" in css


def test_reader_simple_ui_any_order():
    # はじめの画面はなく、開いたらすぐカメラ。ロゴは紹介サイトと同じ。
    # どの順で読んでもよく、値は先頭・おわりは最後に置く。途中で止まったらさいしょにもどす
    js = (ROOT / "read" / "read.js").read_text(encoding="utf-8")
    html = (ROOT / "read" / "index.html").read_text(encoding="utf-8")
    site = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "lp/img/popcorn-logo.webp" in site
    assert '<section class="start" id="start" hidden' in html
    assert '<main class="reader" id="reader">' in html
    assert "undoBtn" not in html and "undoBtn" not in js
    assert 'id="step"' not in html and 'id="guide"' not in html
    assert re.search(r'<button class="reset-btn" id="clearBtn"[^>]*aria-label="さいしょから"[^>]*>\s*<svg', html)
    assert "\n  start();\n" in js
    assert 'get("cam") === "front"' in js
    assert "IDLE_RESET_MS" in js and "setInterval(checkIdle" in js
    assert "restartFromEdge()" in js
    assert "はしのブロックから" not in js