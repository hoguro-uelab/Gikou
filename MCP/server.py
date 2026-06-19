"""
Qiita MCP Server
Claudeから呼び出してQiitaの記事（非公開・限定共有）の作成・管理を行うMCPサーバー

Qiita API v2 には「下書き」を直接扱う機能がないため、本サーバでは記事を
private（限定共有）として作成し、公開はQiitaのWeb画面から手動で行う運用とする。
"""

import asyncio
import json
import os
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    TextContent,
    Tool,
)

# プロジェクトルート（MCP/ の親ディレクトリ）の .env を読み込む。
# uv run --directory MCP で起動されても確実に参照できるよう、絶対パスで指定する。
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

QIITA_API_BASE = "https://qiita.com/api/v2"

app = Server("qiita-mcp")


def get_token() -> str:
    token = os.environ.get("QIITA_ACCESS_TOKEN", "")
    if not token:
        raise ValueError("QIITA_ACCESS_TOKEN が設定されていません")
    return token


def qiita_headers() -> dict:
    return {
        "Authorization": f"Bearer {get_token()}",
        "Content-Type": "application/json",
    }


# ────────────────────────────────────────────
# ツール定義
# ────────────────────────────────────────────

@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="create_qiita_item",
            description=(
                "Qiitaに新しい記事を非公開（限定共有）として作成する。"
                "タイトル・本文(Markdown)・タグを受け取り、private記事として投稿する。"
                "公開はQiitaのWeb画面から手動で行う。成功すると記事IDとURLを返す。"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "記事タイトル",
                    },
                    "body": {
                        "type": "string",
                        "description": "記事本文（Markdown形式）",
                    },
                    "tags": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "タグ名のリスト（例: [\"C++\", \"cmake\"]）",
                    },
                },
                "required": ["title", "body", "tags"],
            },
        ),
        Tool(
            name="update_qiita_item",
            description=(
                "既存のQiita記事（非公開）を更新する。"
                "記事IDと更新内容を受け取り、タイトル・本文・タグを上書きする。"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "item_id": {
                        "type": "string",
                        "description": "更新対象のQiita記事ID",
                    },
                    "title": {
                        "type": "string",
                        "description": "新しいタイトル",
                    },
                    "body": {
                        "type": "string",
                        "description": "新しい本文（Markdown形式）",
                    },
                    "tags": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "新しいタグのリスト",
                    },
                },
                "required": ["item_id", "title", "body", "tags"],
            },
        ),
        Tool(
            name="list_qiita_private_items",
            description=(
                "自分のQiita非公開（限定共有）記事の一覧を取得する。"
                "記事ID・タイトル・更新日時を返す。"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "per_page": {
                        "type": "integer",
                        "description": "取得件数（デフォルト20、最大100）",
                        "default": 20,
                    }
                },
                "required": [],
            },
        ),
        Tool(
            name="get_qiita_item",
            description="指定した記事IDのQiita記事の詳細（タイトル・本文・タグ）を取得する。",
            inputSchema={
                "type": "object",
                "properties": {
                    "item_id": {
                        "type": "string",
                        "description": "取得対象のQiita記事ID",
                    }
                },
                "required": ["item_id"],
            },
        ),
    ]


# ────────────────────────────────────────────
# ツール実装
# ────────────────────────────────────────────

def build_tags(tag_names: list[str]) -> list[dict]:
    """タグ名リスト → Qiita APIのtags形式に変換"""
    return [{"name": t, "versions": []} for t in tag_names]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    async with httpx.AsyncClient() as client:

        if name == "create_qiita_item":
            payload = {
                "title": arguments["title"],
                "body": arguments["body"],
                "tags": build_tags(arguments["tags"]),
                "private": True,   # 必ず非公開（限定共有）として作成
                "tweet": False,
            }
            resp = await client.post(
                f"{QIITA_API_BASE}/items",
                headers=qiita_headers(),
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            result = {
                "status": "created",
                "item_id": data["id"],
                "title": data["title"],
                "url": data["url"],
                "private": data["private"],
            }
            return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

        elif name == "update_qiita_item":
            payload = {
                "title": arguments["title"],
                "body": arguments["body"],
                "tags": build_tags(arguments["tags"]),
                "private": True,
            }
            resp = await client.patch(
                f"{QIITA_API_BASE}/items/{arguments['item_id']}",
                headers=qiita_headers(),
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            result = {
                "status": "updated",
                "item_id": data["id"],
                "title": data["title"],
                "url": data["url"],
            }
            return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

        elif name == "list_qiita_private_items":
            per_page = arguments.get("per_page", 20)
            resp = await client.get(
                f"{QIITA_API_BASE}/authenticated_user/items",
                headers=qiita_headers(),
                params={"per_page": per_page, "page": 1},
                timeout=30,
            )
            resp.raise_for_status()
            items = resp.json()
            drafts = [
                {
                    "item_id": it["id"],
                    "title": it["title"],
                    "private": it["private"],
                    "updated_at": it["updated_at"],
                    "url": it["url"],
                }
                for it in items
                if it.get("private")  # 非公開（限定共有）のみ返す
            ]
            return [TextContent(type="text", text=json.dumps(drafts, ensure_ascii=False, indent=2))]

        elif name == "get_qiita_item":
            resp = await client.get(
                f"{QIITA_API_BASE}/items/{arguments['item_id']}",
                headers=qiita_headers(),
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            result = {
                "item_id": data["id"],
                "title": data["title"],
                "body": data["body"],
                "tags": [t["name"] for t in data["tags"]],
                "private": data["private"],
                "url": data["url"],
                "updated_at": data["updated_at"],
            }
            return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

        else:
            return [TextContent(type="text", text=f"未知のツール: {name}")]


# ────────────────────────────────────────────
# エントリーポイント
# ────────────────────────────────────────────

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
