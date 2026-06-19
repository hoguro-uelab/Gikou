# Qiita MCP Server

ClaudeからQiitaの記事（非公開・限定共有）の作成・管理を行うMCPサーバーです。
GitHub MCPと組み合わせることで、コミット履歴から記事を自動生成できます。

> **メモ:** Qiita API v2 には「下書き」を直接扱う機能がありません。本サーバは記事を
> `private`（限定共有）として作成し、公開はQiitaのWeb画面から手動で行う運用です。

## セットアップ

### 1. 依存パッケージのインストール

[uv](https://docs.astral.sh/uv/) を使うのが簡単です（Python の取得・仮想環境・依存解決をまとめて行います）。

```bash
cd MCP
uv sync           # 依存をインストール
uv run server.py  # 起動確認（Ctrl-C で終了）
```

pip を使う場合（Python 3.10 以上）：

```bash
cd MCP
python -m venv .venv && . .venv/bin/activate
pip install mcp httpx
```

### 2. Qiitaアクセストークンの取得

1. https://qiita.com/settings/tokens/new を開く
2. スコープで `read_qiita` と `write_qiita` にチェック
3. 発行されたトークンをコピー

### 3. Claude Desktopの設定

`~/Library/Application Support/Claude/claude_desktop_config.json`（Mac）を編集：

```json
{
  "mcpServers": {
    "qiita": {
      "command": "uv",
      "args": ["run", "--directory", "/絶対パス/MCP", "server.py"],
      "env": {
        "QIITA_ACCESS_TOKEN": "取得したトークン"
      }
    },
    "github": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-github"],
      "env": {
        "GITHUB_PERSONAL_ACCESS_TOKEN": "GitHubトークン"
      }
    }
  }
}
```

> uv を使わない場合は `"command"` に venv の python 絶対パス（例: `/絶対パス/MCP/.venv/bin/python`）、
> `"args"` に `["/絶対パス/MCP/server.py"]` を指定してください。

### 4. Claude Desktopを再起動

## Claude Code（CLI）で使う場合

`/qiita-draft` スラッシュコマンド（`.claude/commands/qiita-draft.md`）は **Claude Code の機能**です。
これを使うには、Qiita MCP を **Claude Code 側**に登録する必要があります。
本リポジトリにはプロジェクトスコープの設定 `.mcp.json`（リポジトリ直下）を同梱しています。

```json
{
  "mcpServers": {
    "qiita": {
      "command": "uv",
      "args": ["run", "--directory", "MCP", "server.py"],
      "env": {
        "QIITA_ACCESS_TOKEN": "${QIITA_ACCESS_TOKEN}"
      }
    }
  }
}
```

トークンはファイルに直接書かず、環境変数 `QIITA_ACCESS_TOKEN` を展開します。
そのため **Claude Code を起動するシェルで環境変数を設定**してください：

```bash
export QIITA_ACCESS_TOKEN="取得したトークン"   # ~/.bashrc 等に書いておくと毎回不要
claude                                          # リポジトリ直下で起動
```

初回はプロジェクトの `.mcp.json` を信頼するか確認されるので承認します。
接続確認は次のいずれかで行います：

```bash
claude mcp list      # qiita が ✓ connected か
```
```
/mcp                 # セッション内。create_qiita_item など4ツールが見えればOK
```

接続できたら `/qiita-draft` で記事生成・投稿ができます（詳細は `/qiita-draft` のヘルプ参照）。

## 使い方（Claudeへの指示例）

```
リポジトリ「owner/my-cpp-project」の直近5コミットを見て、
変更内容をQiitaに非公開記事としてまとめてください。
タグは C++, CMake, 開発日記 で。
```

Claudeが自動で：
1. GitHub MCPでコミット履歴・diffを取得
2. 記事タイトル・本文を生成
3. Qiita MCPで非公開記事として保存
4. 記事URLを返す

## 提供ツール

| ツール名 | 説明 |
|---|---|
| `create_qiita_item` | 記事を非公開（限定共有）で新規作成 |
| `update_qiita_item` | 既存の非公開記事を更新 |
| `list_qiita_private_items` | 非公開記事の一覧を取得 |
| `get_qiita_item` | 記事の詳細を取得 |

## 注意

- Qiita API v2 には「下書き」機能がないため、記事は `private: true`（非公開・限定共有）として作成されます
- `create_qiita_item` は必ず `private: true` で作成します
- 公開はQiitaのWeb画面から手動で行ってください（意図しない公開を防ぐため）
