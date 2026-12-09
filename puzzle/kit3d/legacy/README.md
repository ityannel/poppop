# 古い形の道具ピースを使うためのプレート

> **刷ってしまった古い `1-white` / `2-white` / `3-white`（すきま 0.25、コミット 68bed0f の形）専用。**
> 新しい `-v2` のピースとはつながらない。まぜて使わないこと。新しく全部刷るなら、`../plates/` の `-v2` を使う。

古い道具ピースは、新しい形とつながらない。そこで、まだ刷っていない **値** と **Display.** だけを、古い道具ピースに合わせて作った。

| ファイル | 中身 | 本体の色 |
|---|---|---|
| `4-green-legacy.stl` | `[5, 3, 8, 1, 6]`（お題に使う）、2026、"popcorn"、"?" >> Input | 緑 |
| `5-pink-legacy.stl` | Display.（**数**を受けとる） | ピンク |

文字を白にする刷り方は `../plates/PRINT.md` の「文字を白にする」と同じ（6.2 mm の層で白に替える）。

## 古い道具ピースのうち、使うもの

Sum（`1-white`）、Sort と Reverse と Factorial と Length（`2-white`）、Take (2) と First（`3-white`）。
Chars・Unique・Join・Map など、ほかの古いピースは、出っぱりが抜けるので、これらのお題では使わない。

## お題（答えが 1 つだけ。`tests/test_puzzle_3d.py` が確かめる）

どれも `[5, 3, 8, 1, 6]` から始めて、数で終わる Display. につなぐ。

| お題 | 道具（使うもの。のこりは、はまらない・おとり） | こたえ |
|---|---|---|
| 大きい 2 つ | Sort, Reverse, Take (2), Sum, First | 14 |
| 小さい 2 つ | Sort, Take (2), Sum, Length, First | 4 |
| うしろの 2 つ | Reverse, Take (2), Sum, Length, First | 7 |
| 足して、かいじょう | Sort, Take (2), Sum, Factorial, First | 24 |

予定図は `plan.png`。

## 気をつけること

- 古い道具のくぼみは、すきま 0.25 mm できつい。入らないときは、出っぱりの側面を紙ヤスリ（#400 くらい）で軽く削る
- 古い道具ピースどうしは、横に動かせる（1 mm くらいの遊び）。Display. には 0.5 mm くらいの遊びで止まる
- Display. は数で終わるお題のためのもの。文字やリストは受けとらない
- 作り直すとき: `python tools/build_puzzle_3d.py --fonts <フォルダ> --legacy`（古い形の計算は `tools/puzzle_3d_legacy_shapes.py`）
