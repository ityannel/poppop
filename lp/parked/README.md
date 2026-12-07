# しまってあるもの

## 03 パイプライン工作室（2026-12-07 にしまった）

標準関数図鑑と入れかえるために、いったん外した。消してはいない。

- `lab.html` … 日本語ページの section。`lab.en.html` は英語版（見比べ用）
- 動かすコードは `lp/lp.js` の「03 lab」にそのまま残っている。`#lab` がページにあるときだけ動く
- 見た目は `lp/lp.css` と `lp/homepage.css` の `.lab` まわりに残っている
- 英語の言いかえは `tools/build_en_page.py` の `LAB`。`id="lab"` があるときだけ使われる
- 中身のデータとテストは `lp/data.js` / `lp/data.en.js` の `lab` と `tests/test_landing_page.py` に残っている

戻すとき：

1. `lab.html` の section（1 行目のコメントは除く）を、`index.html` の `#order` の section の次に貼る
2. 上のメニューに `<a href="#lab">遊ぶ</a>` を戻す（英語は `tools/build_en_page.py` の TEXT に `('<a href="#lab">遊ぶ</a>', '<a href="#lab">Play</a>')`）
3. 図鑑と両方置くなら、どちらかの番号（`<span>03</span>` と `data-win`）をずらす
4. `python3 tools/build_en_page.py` で英語版を作り直す
