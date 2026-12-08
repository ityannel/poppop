# ピース用シール

`cards.html` の「ピース形のシール・表／裏の QR」で印刷する画像と、ピースの外形です。どれも `tools/build_puzzle_stickers.py` が `puzzle-data.json` から作ります。カードを足したり言葉を変えたりしたら作り直してください。

- `<ID>.png` … 1 ピース分の表のシール（コードと絵）。79 × 84 mm、400 dpi。
- `back/<ID>.png` … 同じピースの裏に貼るシール。形は表と左右反対で、QR を大きく描いてあります。ピースを裏返して読みます。
- `cut.svg` … ピースの外形（赤い 0.1 mm の線、mm 単位）。レーザーカッターやカッティングマシン用。

絵はリポジトリにある `lp/img/` のドット絵（ポップコーンとシンシン）を使っています。
フォントは Google Fonts の LINE Seed JP・Silkscreen・JetBrains Mono（どれも SIL Open Font License）で、画像の中に描きこんであるだけなので、フォントファイルはリポジトリに入れていません。
