"use strict";

import assert from "node:assert/strict";

await import("./popcorn-localization.js");
const { errorLine, localizeError } = globalThis.PopCornLocalization;

assert.equal(
  localizeError("NameError: Variable 'missing' is not defined."),
  "名前エラー: 変数「missing」は定義されていません。",
);
assert.equal(
  localizeError("SyntaxError: Unexpected character '!' on line 2, column 5"),
  "文法エラー: 使用できない文字 '!' があります。（2行目）",
);
assert.equal(
  localizeError("TypeError: Filter block must return Bool"),
  "型エラー: Filter のブロックは Bool を返す必要があります。",
);
assert.equal(
  localizeError("SyntaxError: Cannot call 'Add' without '>>' at line 3, column 1"),
  "文法エラー: 関数「Add」は >> の右側で呼び出してください。（3行目）",
);
assert.equal(errorLine("ParseError: something at line 14, column 3"), 14);
assert.equal(
  localizeError("SyntaxError: A ':' body runs to the end of its line; start 'else' on a new line at line 2, column 9"),
  "文法エラー: 「:」のあとの本体は、その行の終わりまでです。「else」は次の行に書いてください。（2行目）",
);
assert.equal(
  localizeError("SyntaxError: Expected an indented body after ':' in function 'F' at line 1, column 13"),
  "文法エラー: 「:」のあとに本体がありません。同じ行に書くか、次の行から字下げして書いてください（function 'F'）。（1行目）",
);
assert.equal(
  localizeError("SyntaxError: 'Map Check' is not allowed as a process-name body; write a block: 'Map:' at line 1, column 12"),
  "文法エラー: 「Check」は処理名渡しでは書けません。「Map:」のようにブロックで書いてください。（1行目）",
);

assert.equal(
  localizeError("SyntaxError: Blocks are written with ':' and indentation, not braces: start Map with ':' at line 1, column 21"),
  "文法エラー: ブロックは { } ではなく、「:」と字下げで書きます。Map を「:」で始めて、本体を次の行から字下げしてください。（1行目）",
);
assert.equal(
  localizeError("SyntaxError: Write the body of Map on the next line, indented; for one expression, write 'Map (...)' at line 1, column 16"),
  "文法エラー: Map の本体は、次の行から字下げして書きます。式 1 つだけなら「Map (...)」と書けます。（1行目）",
);
assert.equal(
  localizeError("Warning: Single-quoted strings do not interpolate; use a double-quoted string to insert values at line 3, column 5"),
  `注意: 単一引用符 ' の文字列では、{…} は補間されず、そのまま文字になります。値を入れたいときは、二重引用符 " の文字列を使います。（3行目）`,
);

assert.equal(
  localizeError("RuntimeError: Sqrt requires a non-negative Num"),
  "実行時エラー: Sqrt には 0 以上の数を渡してください。",
);
assert.equal(
  localizeError("RuntimeError: Pow is undefined for this value"),
  "実行時エラー: 「Pow」は、この値では計算できません。",
);
assert.equal(
  localizeError("RuntimeError: Log base must be positive and not 1"),
  "実行時エラー: Log の底は、0 より大きく、1 以外の数にしてください。",
);


assert.equal(
  localizeError("SyntaxError: Missing '.' at the end of the statement at line 1, column 6"),
  "文法エラー: 文の終わりに「.」がありません。（1行目）",
);
assert.equal(
  localizeError("SyntaxError: Expected ')', but got '2' at line 1, column 4"),
  "文法エラー: 「)」が必要ですが、「2」が見つかりました。（1行目）",
);
assert.equal(
  localizeError("RuntimeError: Recursion is too deep (more than 10000 nested function calls); check that the function has a case that stops calling itself"),
  "実行時エラー: 関数の呼び出しが深すぎます（10000 段を超えました）。自分を呼ぶのを止める場合（Return や Check の分岐）があるか確かめてください。",
);
assert.equal(
  localizeError("TypeError: Cannot cast 'true' (Bool) to Num"),
  "型エラー: 「true」（Bool）は数に変換できません。",
);

// 他の言語の書き方へのヒント（日本語）は、訳したエラーの次の行に、そのまま続ける
assert.equal(
  localizeError("SyntaxError: Unexpected character '=' on line 1, column 3\n  ヒント: PopCorn に = の代入はありません。名前は右に書きます: `5 >> x.`"),
  "文法エラー: 使用できない文字 '=' があります。（1行目）\nヒント: PopCorn に = の代入はありません。名前は右に書きます: `5 >> x.`",
);
assert.equal(errorLine("SyntaxError: Unexpected character '=' on line 4, column 3\n  ヒント: x"), 4);
assert.equal(
  localizeError("Warning: '>> print' only stores the value under the name 'print'; to call the process, write '>> Display' at line 2, column 9"),
  "注意: 「>> print」は、値に print という名前を付けるだけで、表示も計算もしません。処理を呼ぶときは「>> Display」と大文字で書きます。（2行目）",
);
console.log("Playground Japanese localization tests passed.");
