# fetch-kifu

wdoor floodgateから棋譜を取得し、kifu_db.txt形式に変換して追記するスキルです。

## 使い方

```
/fetch-kifu [N]
/fetch-kifu --archive [YEAR]
```

- `/fetch-kifu [N]` — 今日の完了済み対局から最大N局取得（省略時は10）
- `/fetch-kifu --archive [YEAR]` — 指定年のアーカイブを一括取得（省略時は2025）

---

## モードA: 今日の対局を取得

### Step 1: 完了済み対局一覧を取得

`https://wdoor.c.u-tokyo.ac.jp/shogi/x/today` のHTMLを取得し、
`blackwin` または `whitewin` の結果がついている対局のCSAファイル名を最大N個列挙する。

```html
<!-- この形式の行からCSAファイル名とresultを抽出する -->
<span class="aright gi-moves">71</span> ... <span class="gi-result">blackwin</span>(<a href="wdoor+floodgate-300-10F+...+YYYYMMDDHHMMSS.csa">csa</a>)
```

手数が0の行は進行中なので除外すること。

### Step 2: CSAファイルを取得

```
https://wdoor.c.u-tokyo.ac.jp/shogi/x/today/<ファイル名>
```

### Step 3: 変換・追記

下記「共通: CSA→kifu_db変換」の手順で変換し、kifu_db.txtに追記する。

---

## モードB: 年次アーカイブを一括取得

### Step 1: 前提確認

以下のコマンドで `7z` が使えるか確認する：
```bash
which 7z
```
インストールされていなければユーザーに `sudo apt install p7zip-full` を案内して中断する。

### Step 2: アーカイブをダウンロード

```bash
YEAR=${1:-2025}
ARCHIVE_URL="https://wdoor.c.u-tokyo.ac.jp/archive/wdoor${YEAR}.7z"
DEST="/tmp/wdoor${YEAR}.7z"

# 既にダウンロード済みならスキップ
if [ ! -f "$DEST" ]; then
    curl -L -o "$DEST" "$ARCHIVE_URL"
fi
```

### Step 3: 展開

```bash
EXTRACT_DIR="/tmp/wdoor_archive"
mkdir -p "$EXTRACT_DIR"
7z x "$DEST" -o"$EXTRACT_DIR" -y
```

展開後のディレクトリ構造を `find "$EXTRACT_DIR" -name "*.csa" | head -3` で確認し、
CSAファイルのパス一覧を取得する。

### Step 4: Pythonスクリプトを配置

以下の内容で `/tmp/csa_to_kifudb.py` を作成する：

```python
#!/usr/bin/env python3
"""CSAファイルをkifu_db.txt形式に変換する"""
import sys, re, os, glob

KIFU_DB = "/home/hibiki/Gikou/kifu_db.txt"

def parse_csa(csa_text):
    lines = csa_text.splitlines()
    sente = gote = date = result = None
    moves = []
    for line in lines:
        line = line.strip()
        if line.startswith("N+"):
            sente = line[2:]
        elif line.startswith("N-"):
            gote = line[2:]
        elif line.startswith("$START_TIME:"):
            date = line.split(":", 1)[1].strip()[:10].replace("/", "-")
        elif re.match(r'^[+-][0-9]{4}[A-Z]{2}$', line):
            moves.append(line[1:])
        elif line.startswith("'summary:"):
            m = re.search(r"'summary:\w+:(\S+) win:(\S+) lose", line)
            if m:
                result = 1 if m.group(1) == sente else 2
            else:
                result = 0
    if result is None:
        result = 0
    return sente, gote, date, result, moves

def count_existing_games(path):
    """kifu_db.txtの現在の局数を返す（ヘッダ行=奇数行を数える）"""
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as f:
        return sum(1 for i, _ in enumerate(f) if i % 2 == 0)

def load_existing_ids(path):
    """重複チェック用に既存の対局IDセットを返す（先手名+後手名+日付で識別）"""
    ids = set()
    if not os.path.exists(path):
        return ids
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 4:
                ids.add((parts[2], parts[3], parts[1]))  # (sente, gote, date)
    return ids

def convert_files(csa_files):
    existing_count = count_existing_games(KIFU_DB)
    existing_ids = load_existing_ids(KIFU_DB)
    added = skipped = 0
    with open(KIFU_DB, "a", encoding="utf-8") as out:
        for i, path in enumerate(csa_files):
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    csa_text = f.read()
                sente, gote, date, result, moves = parse_csa(csa_text)
                if not moves or not sente or not date:
                    skipped += 1
                    continue
                key = (sente, gote, date)
                if key in existing_ids:
                    skipped += 1
                    continue
                game_num = existing_count + added + 1
                header = f"{game_num} {date} {sente} {gote} {result} {len(moves)} Floodgate Unknown"
                out.write(header + "\n")
                out.write(" ".join(moves) + "\n")
                existing_ids.add(key)
                added += 1
            except Exception as e:
                skipped += 1
    return added, skipped

if __name__ == "__main__":
    csa_files = sys.argv[1:]
    if not csa_files:
        print("Usage: python3 csa_to_kifudb.py <csa_files...>")
        sys.exit(1)
    added, skipped = convert_files(csa_files)
    total = count_existing_games(KIFU_DB)
    print(f"追加: {added}局 / スキップ: {skipped}局 / kifu_db.txt合計: {total}局")
```

### Step 5: 一括変換・追記

```bash
# CSAファイルを全件処理（xargsで分割して渡す）
find "$EXTRACT_DIR" -name "*.csa" | sort | xargs -n 500 python3 /tmp/csa_to_kifudb.py
```

### Step 6: 後片付け（任意）

```bash
# 展開ファイルを削除（アーカイブ本体は再利用のため残す）
rm -rf "$EXTRACT_DIR"
```

---

## 共通: CSA→kifu_db変換ルール

**kifu_db.txt の1レコード = 2行:**

```
<番号> <日付> <先手名> <後手名> <結果> <手数> <棋戦> <戦型>
<指し手 スペース区切り>
```

| フィールド | 取得元 |
|-----------|--------|
| 番号 | 既存局数+連番 |
| 日付 | `$START_TIME:` → `YYYY-MM-DD` |
| 先手名 | `N+` |
| 後手名 | `N-` |
| 結果 | `'summary:` → 先手勝ち=`1` / 後手勝ち=`2` / その他=`0` |
| 手数 | `^[+-][0-9]{4}[A-Z]{2}$` にマッチする行数 |
| 棋戦 | `Floodgate` 固定 |
| 戦型 | `Unknown` 固定 |

指し手行の先頭 `+`/`-` は除去する。`%TORYO` 等の終局記号は含めない。

---

## Step 7: 結果を報告

追加した局数、スキップした局数（不完全・重複）、kifu_db.txtの合計局数を報告する。
