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
        assert entry["ja"] and entry["en"] and entry["code"] and entry["out"], entry["name"]
        assert not entry["ja"].endswith("。"), entry["name"]
        assert not re.search(r"[぀-ヿ㐀-鿿]", entry["en"] + entry.get("outEn", "")), entry["name"]


def test_lab_is_parked_and_the_dex_is_on_both_pages():
    for page in ("index.html", "en/index.html"):
        html = (ROOT / page).read_text(encoding="utf-8")
        assert 'id="lab"' not in html
        assert 'id="zukan"' in html and "zukan-data.js" in html
        assert 'href="#lab"' not in html
    parked = (ROOT / "lp" / "parked" / "lab.html").read_text(encoding="utf-8")
    assert 'id="lab"' in parked and 'id="labTrack"' in parked
