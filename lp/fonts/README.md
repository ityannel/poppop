# 見出しのフォント

`cp-period.woff2` は「チェックポイント．（ピリオド）」Version 2.12（作者 マルセ／[よく飛ばない鳥](https://yokutobanaitori.web.fc2.com/)）を、`index.html` と `lp/lp.js`（きまりのカードの見出しはここにある）に出てくる文字・かな・英数字だけに減らして WOFF2 にしたもの。

- 作者のガイドライン（https://yokutobanaitori.web.fc2.com/guideline.html）で、Web フォントとしての利用、サブセット化、WOFF への変換は自由とされている
- 字形・フォント名・著作権表示は変えていない
- 作者のガイドラインでクレジットは任意。ページには出していない（2026-12-07 いちゃの判断）

見出しやカードに新しい漢字を足したときは、配布元の `cp_period.ttf` から作り直す：

```bash
pip install fonttools brotli
python3 -c "import sys; s=''.join(open(p, encoding='utf-8').read() for p in ['index.html', 'lp/lp.js']); k=''.join(chr(c) for c in [*range(0x20, 0x7f), *range(0x3000, 0x3100), *range(0xff01, 0xff5f)]); print(''.join(sorted(set(c for c in s if ord(c) > 0x2000) | set(k))))" > /tmp/chars.txt
pyftsubset cp_period.ttf --text-file=/tmp/chars.txt --flavor=woff2 --output-file=lp/fonts/cp-period.woff2 --name-IDs='*' --name-languages='*' --name-legacy --layout-features='*' --no-hinting
```

`tests/test_landing_page.py` が、見出しとカードの字がすべて入っているかを見張っている（fonttools がないときは飛ばす）。
