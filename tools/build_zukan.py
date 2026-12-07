"""03 標準関数図鑑のデータ（lp/zukan-data.js）を作る。

並ぶ関数は、仕様書（popcorn_specification.md）の「標準関数一覧」の表と同じ。
ここには、図鑑に出す一言（日本語・英語）と、例のコードを書く。
例の答えは、本物の処理系で計算する（毎回かわるものや、外に働きかけるものだけ、答えを書く）。

    python3 tools/build_zukan.py

仕様書に関数が増えたら、ENTRIES に足してから作り直す（tests/test_zukan.py が見張る）。
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from popcorn_lang import pop_stdlib  # noqa: E402
from popcorn_lang.environment import Environment  # noqa: E402
from popcorn_lang.evaluator import Evaluator, format_popcorn_str  # noqa: E402
from popcorn_lang.lexer import Lexer  # noqa: E402
from popcorn_lang.parser import Parser  # noqa: E402

SPEC = ROOT / "popcorn_specification.md"
OUTPUT = ROOT / "lp" / "zukan-data.js"

# 図鑑の「タイプ」。仕様書の分類をまとめたもの
TYPES = [
    ("flow", "ながれ", "Flow", ("ストリーム", "制御")),
    ("num", "数", "Number", ("数値",)),
    ("text", "文字", "Text", ("文字列",)),
    ("list", "まとまり", "Collection", ("コレクション",)),
    ("conv", "変換", "Convert", ("型", "値", "変換", "JSON")),
    ("time", "時間", "Time", ("時間",)),
    ("io", "外と話す", "Outside", ("入出力", "AI")),
    ("test", "テスト", "Test", ("テスト", "エラー")),
]

# 名前: (日本語の一言, English, 例のコード（None なら DOCS の最初の例）, 書いておく答え (ja, en)（None なら計算する）)
ENTRIES = {
    # ながれ
    "Map": ("ひとつずつ変える", "Change each item", "[1, 2, 3] >> Map (@ * 2).", None),
    "Filter": ("合うものだけ残す", "Keep the ones that match", "[1, 2, 3, 4] >> Filter (@ % 2 == 0).", None),
    "Count": ("合うものを数える", "Count the ones that match", "[3, 8, 5, 10] >> Count (@ > 4).", None),
    "Any": ("ひとつでも合えば true", "true if any matches", "[72, 45, 90] >> Any (@ < 60).", None),
    "All": ("ぜんぶ合えば true", "true if all match", "[72, 85, 90] >> All (@ >= 60).", None),
    "Reduce": ("ひとつにまとめる", "Fold into one value", "[1, 2, 3] >> Reduce(10) Add.", None),
    "Sort": ("小さい順に並べる", "Sort small to big", "[3, 1, 2] >> Sort.", None),
    "SortDesc": ("大きい順に並べる", "Sort big to small", "[3, 1, 2] >> SortDesc.", None),
    "Group": ("なかま分けする", "Sort into groups", '["apple", "avocado", "banana"] >> Group (@ >> First).', None),
    "Fork": ("いくつかに分けて計算", "Branch into several results", "[3, 8, 4] >> Fork(Sum, Max).", None),
    "Update": ("辞書の一部を書きかえる", "Rewrite part of a Dict", '{"name": "Ada", "score": 10} >> Update:\n    15 >> @::score.', None),
    "Check": ("条件で分かれる", "Branch on conditions", '7 >> Check:\n    when @ > 5: "big"\n    else: "small"', None),
    "Loop": ("止めるまでくり返す", "Repeat until Break", "1 >> Loop:\n    @ >> Break when @ > 50.\n    @ * 2.", None),
    "Try / Catch": ("エラーを受け止める", "Catch an error", '"abc" >> Try:\n    @ >> Num.\nCatch:\n    0.', None),
    "Return": ("関数をここで終える", "End a function here", '(n) >> pop Sign2:\n    "zero" >> Return when n == 0.\n    "not zero".\n\n0 >> Sign2.', None),
    "Break": ("Loop をここで終える", "End a Loop here", "0 >> Loop:\n    @ >> Break when @ >= 3.\n    @ + 1.", None),
    # 数
    "Add": ("足す・つなげる", "Add or join", "(2, 3) >> Add.", None),
    "Div": ("割り算（整数）", "Whole-number division", "(17, 5) >> Div.", None),
    "Sum": ("合計", "Total", "[1, 2, 3] >> Sum.", None),
    "Average": ("平均", "Average", "[70, 80, 90] >> Average.", None),
    "Max": ("いちばん大きい", "The biggest", "[3, 9, 4] >> Max.", None),
    "Min": ("いちばん小さい", "The smallest", "[3, 9, 4] >> Min.", None),
    "Round": ("四捨五入", "Round", "3.14159 >> Round(2).", None),
    "Abs": ("マイナスを取る", "Drop the minus sign", "-7 >> Abs.", None),
    "Fixed": ("小数の桁をそろえた文字", "Text with fixed decimals", "3.1 >> Fixed(2).", None),
    "Floor": ("切り捨て", "Round down", "3.7 >> Floor.", None),
    "Ceil": ("切り上げ", "Round up", "3.2 >> Ceil.", None),
    "Sqrt": ("平方根", "Square root", "16 >> Sqrt.", None),
    "Pow": ("累乗", "Power", "(2, 10) >> Pow.", None),
    "Exp": ("e の累乗", "e to the power", "1 >> Exp >> Round(5).", None),
    "Log": ("対数", "Logarithm", "8 >> Log(2).", None),
    "Sin": ("サイン", "Sine", "Pi / 2 >> Sin.", None),
    "Cos": ("コサイン", "Cosine", "0 >> Cos.", None),
    "Tan": ("タンジェント", "Tangent", "Pi / 4 >> Tan >> Round(5).", None),
    "Pi": ("円周率", "Pi", "Pi >> Round(5).", None),
    "E": ("ネイピア数", "Euler's number", "E >> Round(5).", None),
    "Random": ("ランダムな整数", "A random whole number", "(1, 6) >> Random.", ("1〜6 のどれか", "Any of 1 to 6")),
    "Range": ("数を並べる", "A run of numbers", "(1, 5) >> Range.", None),
    "Sign": ("プラスかマイナスか", "Plus or minus", None, None),
    "Trunc": ("小数を切り落とす", "Cut off the decimals", None, None),
    "Clamp": ("範囲に収める", "Keep within a range", None, None),
    "Between": ("範囲の中か", "Is it in a range?", None, None),
    "Mod": ("あまり", "Remainder", "17 >> Mod(5).", None),
    "Gcd": ("最大公約数", "Greatest common divisor", None, None),
    "Lcm": ("最小公倍数", "Least common multiple", None, None),
    "Factorial": ("階乗", "Factorial", None, None),
    "Product": ("ぜんぶ掛ける", "Multiply them all", None, None),
    "Median": ("まん中の値", "The middle value", None, None),
    "Mode": ("いちばん多い値", "The most common value", None, None),
    "Variance": ("分散", "Variance", None, None),
    "StdDev": ("標準偏差", "Standard deviation", None, None),
    "Cumulative": ("ここまでの合計", "Running totals", None, None),
    "Atan": ("アークタンジェント", "Arctangent", None, None),
    "Asin": ("アークサイン", "Arcsine", None, None),
    "Acos": ("アークコサイン", "Arccosine", None, None),
    "Atan2": ("点の向きの角度", "Angle to a point", None, None),
    "Degrees": ("ラジアンを度に", "Radians to degrees", None, None),
    "Radians": ("度をラジアンに", "Degrees to radians", None, None),
    "Hypot": ("斜辺の長さ", "Hypotenuse", None, None),
    "Cbrt": ("立方根", "Cube root", None, None),
    "IsPrime": ("素数か", "Is it prime?", None, None),
    "ToBase": ("n 進数の文字に", "To base-n text", None, None),
    "FromBase": ("n 進数を数に", "From base-n text", None, None),
    "Log2": ("2 が底の対数", "Log base 2", None, None),
    "Log10": ("10 が底の対数", "Log base 10", None, None),
    "Percentile": ("何パーセントの位置の値", "Value at a percentile", None, None),
    "BitAnd": ("ビットの AND", "Bitwise AND", None, None),
    "BitOr": ("ビットの OR", "Bitwise OR", None, None),
    "BitXor": ("ビットの XOR", "Bitwise XOR", None, None),
    "ShiftLeft": ("ビットを左へ", "Shift bits left", None, None),
    "ShiftRight": ("ビットを右へ", "Shift bits right", None, None),
    # 文字
    "Uppercase": ("大文字に", "To uppercase", '"pop" >> Uppercase.', None),
    "Lowercase": ("小文字に", "To lowercase", '"POP" >> Lowercase.', None),
    "Trim": ("前後の空白を取る", "Trim spaces at both ends", '"  hi  " >> Trim.', None),
    "Split": ("区切って分ける", "Split by a separator", '"a,b,c" >> Split(",").', None),
    "Replace": ("置きかえる", "Replace", '"pop corn" >> Replace("corn", "star").', None),
    "Join": ("つなげて文字に", "Join into text", '["a", "b", "c"] >> Join("-").', None),
    "Format": ("{0} に値を入れる", "Fill in {0}", '("{0} + {1}", 2, 3) >> Format.', None),
    "StartsWith": ("○○で始まるか", "Starts with?", '"popcorn" >> StartsWith("pop").', None),
    "EndsWith": ("○○で終わるか", "Ends with?", '"main.pop" >> EndsWith(".pop").', None),
    "PadStart": ("前を埋めて長さをそろえる", "Pad at the start", '"5" >> PadStart(3, "0").', None),
    "PadEnd": ("うしろを埋めて長さをそろえる", "Pad at the end", '"5" >> PadEnd(3, ".").', None),
    "Match": ("パターンに合うか", "Matches a pattern?", '"a1b2" >> Match("[0-9]").', None),
    "FindAll": ("パターンに合う所をぜんぶ", "Find every match", '"a1b22c3" >> FindAll("[0-9]+").', None),
    "ReplaceAll": ("パターンでぜんぶ置きかえる", "Replace every match", '"a1b22" >> ReplaceAll("[0-9]+", "#").', None),
    "Capitalize": ("最初だけ大文字", "Capitalize the first letter", None, None),
    "TitleCase": ("単語の頭を大文字", "Capitalize each word", None, None),
    "SwapCase": ("大文字と小文字を入れかえ", "Swap upper and lower case", None, None),
    "TrimStart": ("前の空白を取る", "Trim spaces at the start", None, None),
    "TrimEnd": ("うしろの空白を取る", "Trim spaces at the end", None, None),
    "TrimPrefix": ("頭の○○を取る", "Remove a prefix", None, None),
    "TrimSuffix": ("おしりの○○を取る", "Remove a suffix", None, None),
    "Lines": ("行ごとに分ける", "Split into lines", None, None),
    "Words": ("単語ごとに分ける", "Split into words", None, None),
    "Chars": ("1 文字ずつに分ける", "Split into characters", None, None),
    "Center": ("まん中にそろえる", "Center the text", None, None),
    "Truncate": ("長い文字を切りつめる", "Shorten long text", None, None),
    "Wrap": ("決まった幅で折り返す", "Wrap at a width", None, None),
    "IsBlank": ("空っぽか", "Is it blank?", None, None),
    "Occurrences": ("何回出てくるか", "How many times it appears", None, None),
    "CodePoint": ("文字の番号", "Character code", None, None),
    "FromCodePoint": ("番号を文字に", "Code to character", None, None),
    "SnakeCase": ("snake_case に", "To snake_case", None, None),
    "KebabCase": ("kebab-case に", "To kebab-case", None, None),
    "CamelCase": ("camelCase に", "To camelCase", None, None),
    "Distance": ("どれだけちがうか", "How different two texts are", None, None),
    "Capture": ("かっこの中を取り出す", "Pull out the groups", None, None),
    "CaptureAll": ("かっこの中をぜんぶ取り出す", "Pull out every group", None, None),
    "Basename": ("パスのファイル名", "File name of a path", None, None),
    "Dirname": ("パスのフォルダ", "Folder of a path", None, None),
    "Extension": ("拡張子", "File extension", None, None),
    "JoinPath": ("パスをつなぐ", "Join path parts", None, None),
    # まとまり
    "Length": ("長さ・個数", "Length", "[4, 5, 6] >> Length.", None),
    "Reverse": ("逆さまにする", "Reverse", "[1, 2, 3] >> Reverse.", None),
    "Get": ("番号やキーで取り出す", "Get by index or key", '{"a": 1, "b": 2} >> Get("b").', None),
    "First": ("最初のひとつ", "The first one", "[7, 8, 9] >> First.", None),
    "Last": ("最後のひとつ", "The last one", "[7, 8, 9] >> Last.", None),
    "IndexOf": ("どこにあるか", "Where it is", '["a", "b", "c"] >> IndexOf("c").', None),
    "Set": ("ひとつを置きかえる", "Replace one item", "[1, 2, 3] >> Set(1, 9).", None),
    "Remove": ("ひとつ取りのぞく", "Remove one item", '{"a": 1, "b": 2} >> Remove("a").', None),
    "Keys": ("キーの一覧", "List of keys", '{"a": 1, "b": 2} >> Keys.', None),
    "Values": ("値の一覧", "List of values", '{"a": 1, "b": 2} >> Values.', None),
    "Entries": ("キーと値の組", "Key and value pairs", '{"a": 1, "b": 2} >> Entries.', None),
    "Merge": ("辞書を合わせる", "Merge two Dicts", '({"a": 1}, {"b": 2}) >> Merge.', None),
    "Contains": ("入っているか", "Is it in there?", "[1, 2, 3] >> Contains(2).", None),
    "Append": ("うしろに足す", "Add to the end", "[1, 2] >> Append(3).", None),
    "Prepend": ("前に足す", "Add to the front", "[2, 3] >> Prepend(1).", None),
    "Insert": ("途中に差しこむ", "Insert in the middle", "[1, 3] >> Insert(1, 2).", None),
    "Repeat": ("くり返す", "Repeat", '"ab" >> Repeat(3).', None),
    "Slice": ("一部を切り出す", "Cut out a part", "[1, 2, 3, 4, 5] >> Slice(1, 3).", None),
    "Array": ("0 で埋めたリスト", "A list of zeros", "3 >> Array.", None),
    "Zip": ("同じ位置どうしを組にする", "Pair items by position", "([1, 2], [10, 20]) >> Zip.", None),
    "Unique": ("ダブりを消す", "Remove duplicates", "[1, 2, 2, 3, 1] >> Unique.", None),
    "Flatten": ("入れ子を一段ほどく", "Unnest one level", "[[1, 2], [3]] >> Flatten.", None),
    "Enumerate": ("番号をつける", "Number the items", '["a", "b"] >> Enumerate.', None),
    "FromEntries": ("組から辞書を作る", "Build a Dict from pairs", '[["a", 1], ["b", 2]] >> FromEntries.', None),
    "GetPath": ("奥の方まで取り出す", "Get from deep inside", '{"a": {"b": [5, 6]}} >> GetPath(["a", "b", 1]).', None),
    "Take": ("前からいくつか", "The first few", None, None),
    "Drop": ("前からいくつか捨てる", "Skip the first few", None, None),
    "TakeLast": ("うしろからいくつか", "The last few", None, None),
    "Chunk": ("いくつかずつに区切る", "Split into chunks", None, None),
    "Sliding": ("窓をずらして並べる", "Sliding windows", None, None),
    "Rotate": ("ぐるっと回す", "Rotate", None, None),
    "Compact": ("null を取りのぞく", "Remove nulls", None, None),
    "Union": ("どちらかにあるもの", "In either", None, None),
    "Intersect": ("両方にあるもの", "In both", None, None),
    "Difference": ("片方にだけあるもの", "Only in the first", None, None),
    "Transpose": ("行と列を入れかえ", "Swap rows and columns", None, None),
    "Cartesian": ("すべての組み合わせ", "Every pairing", None, None),
    "Combinations": ("いくつか選ぶ組み合わせ", "Ways to choose k", None, None),
    "Shuffle": ("ランダムに並べかえ", "Shuffle", "[1, 2, 3, 4] >> Shuffle.", ("[3, 1, 4, 2] など", "e.g. [3, 1, 4, 2]")),
    "Sample": ("ランダムにいくつか選ぶ", "Pick some at random", "[1, 2, 3, 4] >> Sample(2).", ("[4, 1] など", "e.g. [4, 1]")),
    "Tally": ("それぞれ何個あるか", "Count each value", None, None),
    "CountOf": ("○○が何個あるか", "How many of one value", None, None),
    "IsEmpty": ("空っぽか", "Is it empty?", None, None),
    "Pick": ("キーを選んで残す", "Keep some keys", None, None),
    "Omit": ("キーを選んで外す", "Drop some keys", None, None),
    "Invert": ("キーと値を入れかえ", "Swap keys and values", None, None),
    "DeepMerge": ("奥まで辞書を合わせる", "Merge deeply", None, None),
    "SetPath": ("奥の方を書きかえる", "Set deep inside", None, None),
    # 変換
    "Type": ("型の名前", "Name of the type", "[1, 2] >> Type.", None),
    "Num": ("数にする", "To a number", '"42" >> Num.', None),
    "Str": ("文字にする", "To text", "[1, 2] >> Str.", None),
    "List": ("リストにする", "To a list", "(1, 2, 3) >> List.", None),
    "Dict": ("辞書か確かめる", "Check it is a Dict", '{"a": 1} >> Dict.', None),
    "Bool": ("true か false にする", "To true or false", "1 >> Bool.", None),
    "ToJson": ("JSON の文字に", "To JSON text", '{"a": [1, 2]} >> ToJson.', None),
    "FromJson": ("JSON を値に", "From JSON text", "'{\"a\": [1, 2]}' >> FromJson.", None),
    "Default": ("null なら代わりの値", "A fallback for null", None, None),
    "Coalesce": ("最初の null でない値", "The first non-null", None, None),
    "IsNull": ("null か", "Is it null?", None, None),
    "Compare": ("大小をくらべる", "Compare two values", None, None),
    "ToCsv": ("CSV の文字に", "To CSV text", None, None),
    "ParseCsv": ("CSV を読む", "Read CSV", None, None),
    "Base64Encode": ("Base64 にする", "Encode to Base64", None, None),
    "Base64Decode": ("Base64 を戻す", "Decode Base64", None, None),
    "UrlEncode": ("URL 用に書きかえる", "Encode for URLs", None, None),
    "UrlDecode": ("URL の書き方を戻す", "Decode from URLs", None, None),
    "EscapeHtml": ("HTML 用に安全にする", "Make safe for HTML", None, None),
    "Sha256": ("ハッシュ値", "SHA-256 hash", None, None),
    "Uuid": ("世界にひとつの ID", "A unique ID", "null >> Uuid.", ("\"3f2b9c1e-…\" など", "e.g. \"3f2b9c1e-…\"")),
    "QueryString": ("URL の ? のうしろの形に", "To a query string", None, None),
    "ParseQuery": ("URL の ? のうしろを読む", "Read a query string", None, None),
    # 時間
    "Now": ("いまの日時", "The date and time now", "Now >> Get(\"year\").", ("いまの年", "This year")),
    "Sleep": ("少し待つ", "Wait a moment", '"ok" >> Sleep(1).', ("1 秒あとに \"ok\"", "\"ok\" after 1 second")),
    "Date": ("日付を時刻の数に", "Date to a timestamp", None, None),
    "DateParts": ("時刻の数を年・月・日に", "Timestamp to parts", None, None),
    "FormatDate": ("日付の文字にする", "Format a date", None, None),
    "ParseDate": ("日付の文字を読む", "Read a date", None, None),
    "AddDays": ("何日か先へ", "Add days", '"2026-12-07" >> ParseDate >> AddDays(3) >> FormatDate("YYYY-MM-DD").', None),
    "AddMonths": ("何か月か先へ", "Add months", None, None),
    "DiffDays": ("何日はなれているか", "Days between", None, None),
    "Weekday": ("曜日の番号", "Day of the week", None, None),
    "DaysInMonth": ("その月が何日まであるか", "Days in a month", None, None),
    "IsLeapYear": ("うるう年か", "Is it a leap year?", None, None),
    # 外と話す
    "Display": ("画面に出す", "Show on screen", '"hello" >> Display.', ("hello と表示", "Shows hello")),
    "Input": ("入力してもらう", "Ask for input", '"name?" >> Input.', ("入力された文字", "What was typed")),
    "Debug": ("型と値をのぞく", "Peek at type and value", "[1, 2] >> Debug.", ("[DEBUG] (List) [1, 2] と表示", "Shows [DEBUG] (List) [1, 2]")),
    "ReadFile": ("ファイルを読む", "Read a file", '"notes.txt" >> ReadFile.', ("ファイルの中身", "The file's text")),
    "WriteFile": ("ファイルに書く", "Write a file", '("hi", "notes.txt") >> WriteFile.', ("notes.txt に hi", "hi in notes.txt")),
    "Fetch": ("ネットから取ってくる", "Get from the web", '"https://example.com" >> Fetch.', ("ページの中身", "The page's text")),
    "Env": ("環境変数を読む", "Read an environment variable", '"HOME" >> Env.', ("その値か null", "Its value or null")),
    "Args": ("コマンドの引数", "Command-line arguments", "Args.", ("[\"a\", \"b\"] など", "e.g. [\"a\", \"b\"]")),
    "PostFetch": ("ネットに送る", "Post to the web", "('{}', \"https://example.com/api\") >> PostFetch.", ("返ってきた中身", "The reply's text")),
    "HttpRequest": ("どんな HTTP でも送る", "Send any HTTP request", '("GET", "https://example.com", {}, "") >> HttpRequest >> Get("status").', ("200 など", "e.g. 200")),
    "Ask": ("AI に聞く", "Ask the AI", '"What is PopCorn?" >> Ask.', ("AI の答え", "The AI's answer")),
    "AskJson": ("AI に JSON で答えてもらう", "Ask the AI for JSON", '\'Color of an apple as {"color": ...}\' >> AskJson >> Get("color").', ("\"red\" など", "e.g. \"red\"")),
    # テスト
    "Throw": ("エラーを起こす", "Raise an error", '"too big" >> Throw.', ("UserError: too big", "UserError: too big")),
    "Expect": ("思った値か確かめる", "Check the value is right", "(1 + 1, 2) >> Expect.", None),
    "Assert": ("true か確かめる", "Check it is true", "3 > 2 >> Assert.", None),
    "ExpectError": ("エラーになるか確かめる", "Check it fails", '"abc" >> ExpectError(@ >> Num) >> Get("type").', None),
}


# 答えを書いた関数のうち、Playground でも動くもの（ほかは、ネットやファイルや AI が要るのでリンクを出さない）
PLAYABLE = {"Random", "Shuffle", "Sample", "Uuid", "Now", "Sleep", "Display", "Debug", "Throw"}


def playground_source(name, code):
    """Playground で開くコード。答えが見えるように、最後に Display を足す"""
    if name in ("Display", "Debug", "Throw"):
        return code
    last = code.rstrip().splitlines()[-1]
    if last.startswith((" ", "\t")):
        return code.rstrip() + "\n>> Display."
    return code.rstrip()[:-1] + " >> Display."


def spec_rows():
    text = SPEC.read_text(encoding="utf-8")
    section = text[text.index("### 標準関数一覧"):text.index("### AI につなぐ")]
    rows = []
    for line in section.splitlines():
        if not line.startswith("| ") or line.startswith("| 分類") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.split("|")[1:-1]]
        rows.append((cells[0], cells[1].replace("`", "").strip()))
    return rows


def run(code):
    tokens = Lexer(code).tokenize()
    ast = Parser(tokens).parse()
    return asyncio.run(Evaluator().eval(ast, Environment()))


def show(value):
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return format_popcorn_str(value)


def build():
    docs = {d["name"]: d for d in pop_stdlib.DOCS}
    type_of = {cat: key for key, _, _, cats in TYPES for cat in cats}
    rows = spec_rows()
    names = [name for _, name in rows]
    missing = [n for n in names if n not in ENTRIES]
    extra = [n for n in ENTRIES if n not in names]
    if missing or extra:
        raise SystemExit(f"ENTRIES とずれています。足りない: {missing} 余分: {extra}")
    order = {key: i for i, (key, *_rest) in enumerate(TYPES)}
    rows.sort(key=lambda row: order[type_of[row[0]]])
    entries = []
    for no, (cat, name) in enumerate(rows, 1):
        ja, en, code, fixed = ENTRIES[name]
        if code is None:
            code = docs[name]["ex"][0][0]
        entry = {"no": no, "name": name, "type": type_of[cat], "ja": ja, "en": en, "code": code}
        if fixed:
            Parser(Lexer(code).tokenize()).parse()
            entry["out"], entry["outEn"] = fixed
        else:
            entry["out"] = show(run(code))
        if not fixed or name in PLAYABLE:
            entry["play"] = playground_source(name, code)
            Parser(Lexer(entry["play"]).tokenize()).parse()
            if not fixed:
                assert show(run(entry["play"].replace(" >> Display.", ".").replace("\n>> Display.", ""))) == entry["out"], name
        entries.append(entry)
    data = {"types": [{"id": key, "ja": ja, "en": en} for key, ja, en, _ in TYPES], "entries": entries}
    return "window.POP_DEX = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"


def main():
    OUTPUT.write_text(build(), encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
