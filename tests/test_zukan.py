"""03 標準関数図鑑（lp/zukan-data.js）と、しまってあるパイプライン工作室のテスト。"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_zukan  # noqa: E402


def load():
    text = (ROOT / "lp" / "zukan-data.js").read_text(encoding="utf-8")
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def test_data_is_up_to_date():
    assert (ROOT / "lp" / "zukan-data.js").read_text(encoding="utf-8") == build_zukan.build(), "python3 tools/build_zukan.py で作り直す"


def test_every_function_in_the_spec_is_in_the_dex_once():
    names = [entry["name"] for entry in load()["entries"]]
    assert len(names) == len(set(names))
    assert sorted(names) == sorted(name for _, name in build_zukan.spec_rows())
    assert [entry["no"] for entry in load()["entries"]] == list(range(1, len(names) + 1))


def test_entries_have_both_languages_and_no_trailing_period():
    types = {t["id"] for t in load()["types"]}
    for entry in load()["entries"]:
        assert entry["type"] in types
        assert entry["ja"] and entry["en"], entry["name"]
        assert not entry["ja"].endswith("。"), entry["name"]
        assert not re.search(r"[぀-ヿ㐀-鿿]", entry["en"] + entry.get("outEn", "")), entry["name"]
        assert bool(entry.get("out")) == bool(entry.get("outEn")), entry["name"]


TYPE_WORDS = {"Any", "Block", "Bool", "Dict", "Error", "List", "Num", "Str", "Tuple", "null"}


def test_every_entry_shows_its_input_and_output_shape():
    for entry in load()["entries"]:
        given, args, out = entry["sig"]
        assert out, entry["name"]
        for part in (given, args, out):
            words = set(re.findall(r"[A-Za-z]+", part))
            assert words <= TYPE_WORDS, (entry["name"], part)


def test_every_entry_has_a_flow_from_input_to_output():
    for entry in load()["entries"]:
        name, fns, flows = entry["name"], entry["fns"], entry["flows"]
        assert fns and all(fn.strip() for fn in fns), name
        assert 0 <= entry["focus"] < len(fns), name
        word = re.escape(name.split(" ")[0]) + r"\b"
        assert re.search(word, fns[entry["focus"]] + entry.get("setup", "")), name
        head_is_fn = not entry["sig"][0] and len(flows[0]) == len(fns)
        for flow in flows:
            assert len(flow) == len(fns) + (0 if head_is_fn else 1), name
            for text, kind in flow:
                assert set(re.findall(r"[A-Za-z]+", kind)) <= TYPE_WORDS, (name, kind)
            if not entry.get("out"):
                assert flow[-1][0], name
        if len(flows) > 1:
            assert len({flow[0][0] for flow in flows}) == len(flows), name


def test_the_playground_button_is_gone_and_the_count_sits_under_the_pages():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    pager = html.index('class="dex-pager"')
    assert html.index('id="dexFound"') > pager
    script = (ROOT / "lp" / "lp.js").read_text(encoding="utf-8")
    dex = script[script.index("03 標準関数図鑑"):script.index("04 fizzbuzz")]
    assert "playgroundUrl" not in dex and "Playground" not in dex


def test_lab_is_parked_and_the_dex_is_on_both_pages():
    for page in ("index.html", "en/index.html"):
        html = (ROOT / page).read_text(encoding="utf-8")
        assert 'id="lab"' not in html
        assert 'id="zukan"' in html and "zukan-data.js" in html
        assert 'href="#lab"' not in html
    parked = (ROOT / "lp" / "parked" / "lab.html").read_text(encoding="utf-8")
    assert 'id="lab"' in parked and 'id="labTrack"' in parked
