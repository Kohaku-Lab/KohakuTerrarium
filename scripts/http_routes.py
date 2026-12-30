"""Write the tables of all server routes: ``docs/<language>/reference/http-routes.md``.

The rows come from the server's own schema: method, address, the first sentence
of the docstring, and the fields a route takes. Run before a release:

    python scripts/http_routes.py          (with --check: only say which are out of date)
"""

import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIWebSocketRoute

from kohakuterrarium.api.app import create_app

DOCS = Path(__file__).resolve().parents[1] / "docs"

# Families in the order of the page: the start of an address, then the heading
# in each language. The longest start that fits decides; an address that fits
# none gets a heading of its own.
FAMILIES: list[tuple[tuple[str, ...], dict[str, str]]] = [
    (
        (
            "/api/sessions/active",
            "/api/sessions/open",
            "/api/sessions/restore-state",
        ),
        {
            "en": "Running sessions",
            "zh-TW": "執行中的對話",
            "zh-CN": "运行中的对话",
        },
    ),
    (
        ("/api/sessions/topology", "/api/sessions/wiring"),
        {"en": "Channels and wires", "zh-TW": "頻道與接線", "zh-CN": "频道与输出转发"},
    ),
    (
        (
            "/api/sessions/{}/creatures",
            "/api/sessions/{}/input",
            "/api/sessions/{}/pearls",
        ),
        {
            "en": "One running creature",
            "zh-TW": "一隻執行中的生物",
            "zh-CN": "一只运行中的生物",
        },
    ),
    (
        ("/api/sessions/{}/drives",),
        {"en": "Drives", "zh-TW": "Drive", "zh-CN": "Drive"},
    ),
    (
        ("/api/sessions/{}/guests", "/api/link"),
        {
            "en": "Guests of a session",
            "zh-TW": "對話的訪客",
            "zh-CN": "对话的访客",
        },
    ),
    (
        ("/api/sessions",),
        {"en": "Saved sessions", "zh-TW": "存下的對話", "zh-CN": "已保存的对话"},
    ),
    (
        ("/api/given",),
        {
            "en": "Copies from other accounts",
            "zh-TW": "其他帳號送的副本",
            "zh-CN": "其他账号送的副本",
        },
    ),
    (("/api/projects",), {"en": "Projects", "zh-TW": "專案", "zh-CN": "项目"}),
    (("/api/gems", "/api/looks"), {"en": "Gems", "zh-TW": "Gems", "zh-CN": "Gems"}),
    (("/api/stickers",), {"en": "Stickers", "zh-TW": "貼圖", "zh-CN": "贴纸"}),
    (("/api/voice",), {"en": "Voice", "zh-TW": "語音", "zh-CN": "语音"}),
    (("/api/symbionts",), {"en": "Symbionts", "zh-TW": "共生者", "zh-CN": "共生者"}),
    (("/api/files",), {"en": "Files", "zh-TW": "檔案", "zh-CN": "文件"}),
    (("/api/jobs",), {"en": "Long work", "zh-TW": "長時間工作", "zh-CN": "耗时任务"}),
    (
        ("/api/catalog", "/api/registry/extensions"),
        {
            "en": "Catalog and Studio",
            "zh-TW": "目錄與 Studio",
            "zh-CN": "目录与 Studio",
        },
    ),
    (
        ("/api/studio/packages", "/api/studio/starters", "/api/studio/meta"),
        {
            "en": "Studio: packages and starters",
            "zh-TW": "Studio：套件與起始範本",
            "zh-CN": "Studio：扩展包与起始模板",
        },
    ),
    (("/api/settings",), {"en": "Settings", "zh-TW": "設定", "zh-CN": "设置"}),
    (
        ("/api/setup", "/api/programs"),
        {"en": "Setup", "zh-TW": "首次設定", "zh-CN": "首次设置"},
    ),
    (("/api/audit",), {"en": "What is open", "zh-TW": "檢查", "zh-CN": "安全检查"}),
    (
        ("/api/auth",),
        {"en": "Accounts and tokens", "zh-TW": "帳號與 token", "zh-CN": "账号与 Token"},
    ),
    (
        ("/api/remote-access",),
        {
            "en": "Use from other devices",
            "zh-TW": "從其他裝置使用",
            "zh-CN": "从其他设备使用",
        },
    ),
    (
        ("/api/push",),
        {
            "en": "Notifications while KT is closed",
            "zh-TW": "KT 關著時的通知",
            "zh-CN": "KT 关着时的通知",
        },
    ),
    (
        ("/api/nodes", "/api/node", "/api/lab"),
        {"en": "Machines", "zh-TW": "電腦", "zh-CN": "机器"},
    ),
    (
        ("/api/app",),
        {"en": "The installation", "zh-TW": "這份安裝", "zh-CN": "当前安装"},
    ),
    (
        ("/api/extensions",),
        {
            "en": "Interfaces of packages",
            "zh-TW": "套件的介面",
            "zh-CN": "扩展包提供的界面",
        },
    ),
    (
        (
            "/healthz",
            "/readyz",
            "/api/metrics",
            "/api/runtime",
            "/api/attach",
        ),
        {
            "en": "Health, numbers, graph",
            "zh-TW": "健康狀態、數字、關係圖",
            "zh-CN": "健康检查、指标、关系图",
        },
    ),
    (("/ws",), {"en": "WebSockets", "zh-TW": "WebSocket", "zh-CN": "WebSocket"}),
    (
        ("/api/configs", "/api/registry", "/api/studio", "/api/persistence"),
        {"en": "Second addresses", "zh-TW": "第二個位址", "zh-CN": "别名地址"},
    ),
]

PAGES = {
    "en": """---
title: HTTP routes
summary: Every route of the server, with what it does and what it takes.
tags:
  - reference
  - http
  - api
---

# HTTP routes

Every address the server answers at. How to use them, with the answers, the
chat protocol and the conventions: [HTTP API](http.md).

`scripts/http_routes.py` writes this page from the server's own schema; change the
docstring of a route, not this file. **Takes** names the fields of the query
(after `?`) and of the JSON body; `*` marks a required one. `/docs` of a running
server shows the types.
""",
    "zh-TW": """---
title: HTTP route
summary: 伺服器的每個 route、用途和它收哪些欄位。
tags:
  - reference
  - http
  - api
---

# HTTP route

伺服器會回應的每個位址。怎麼用、回什麼、聊天協定和慣例看 [HTTP API](http.md)。

這一頁由 `scripts/http_routes.py` 從伺服器自己的 schema 產生，說明文字維持英文；要改請改 route 的 docstring，
不要改這個檔案。**Takes** 是查詢參數（寫在 `?` 之後）和 JSON 內容的欄位；`*` 表示必填。跑著的伺服器在 `/docs` 顯示型別。
""",
    "zh-CN": """---
title: HTTP 路由
summary: 服务器的全部路由：各自做什么，接收哪些字段。
tags:
  - reference
  - http
  - api
---

# HTTP 路由

服务器能响应的地址全在这里。怎么用、返回什么、聊天协议和各种约定，见 [HTTP API](http.md)。

这一页是 `scripts/http_routes.py` 根据服务器自己的 schema 生成的，所以表里的说明是英文原文。要改说明，就改路由的 docstring，别直接改这个文件。**Takes** 一栏列出查询参数（`?` 后面的部分）和 JSON 请求体的字段，带 `*` 的必填。字段的类型，打开运行中服务器的 `/docs` 查看。
""",
}


@dataclass(frozen=True)
class Route:
    """One row of the tables."""

    method: str
    path: str
    purpose: str
    takes: str = ""


def first_sentence(text: str | None) -> str:
    """The first sentence of a docstring, fit for a table cell."""
    paragraph = " ".join((text or "").strip().split("\n\n")[0].split())
    sentence = re.split(r"(?<=[.!?])\s+(?=[A-Z`])", paragraph, maxsplit=1)[0]
    sentence = re.sub(r":\w+:(?=`)", "", sentence).replace("``", "`")
    parts = sentence.split("`")
    parts[::2] = [part.replace("<", "&lt;") for part in parts[::2]]
    return "`".join(parts).replace("|", "\\|")


def _fields(schema: dict[str, Any], schemas: dict[str, Any]) -> list[str]:
    """The names of a body's fields, required ones marked."""
    if ref := schema.get("$ref"):
        schema = schemas[ref.rsplit("/", 1)[-1]]
    for choice in schema.get("anyOf", ()):
        if fields := _fields(choice, schemas):
            return fields
    required = schema.get("required", ())
    return [
        name + ("*" if name in required else "")
        for name in schema.get("properties", ())
    ]


def _takes(operation: dict[str, Any], schemas: dict[str, Any]) -> str:
    query = [
        parameter["name"] + ("*" if parameter.get("required") else "")
        for parameter in operation.get("parameters", ())
        if parameter["in"] == "query"
    ]
    content = operation.get("requestBody", {}).get("content", {})
    body = [
        field
        for media in content.values()
        for field in _fields(media.get("schema", {}), schemas)
    ]
    parts = ["?" + ", ".join(query)] if query else []
    parts += ["{" + ", ".join(body) + "}"] if body else []
    return " ".join(f"`{part}`" for part in parts)


def _sockets(routes: Iterable[Any]) -> Iterator[Route]:
    for route in routes:
        if isinstance(route, APIWebSocketRoute):
            yield Route("WS", route.path, first_sentence(route.endpoint.__doc__))
        elif (included := getattr(route, "original_router", None)) is not None:
            yield from _sockets(included.routes)


def routes_of(app: FastAPI) -> list[Route]:
    """Every route of ``app`` that its schema shows, and its WebSockets."""
    schema = app.openapi()
    schemas = schema.get("components", {}).get("schemas", {})
    routes = [
        Route(
            method.upper(),
            path,
            first_sentence(operation.get("description")),
            _takes(operation, schemas),
        )
        for path, operations in schema["paths"].items()
        for method, operation in operations.items()
    ]
    return routes + list(_sockets(app.routes))


def _family(path: str) -> int | str:
    """The place of the family of ``path``, or the heading of an unknown one."""
    plain = re.sub(r"\{[^}]*\}", "{}", path)
    starts = [
        (len(start), place)
        for place, (family, _) in enumerate(FAMILIES)
        for start in family
        if plain == start or plain.startswith(start + "/")
    ]
    return max(starts)[1] if starts else "/".join(path.split("/")[:3])


def render(routes: Iterable[Route], language: str) -> str:
    """The page of ``language``."""
    groups: dict[int | str, list[Route]] = {}
    for route in routes:
        groups.setdefault(_family(route.path), []).append(route)
    known = sorted(key for key in groups if isinstance(key, int))
    unknown = sorted(key for key in groups if isinstance(key, str))
    page = [PAGES[language]]
    for key in [*known, *unknown]:
        heading = f"`{key}`" if isinstance(key, str) else FAMILIES[key][1][language]
        page.append(f"## {heading}\n")
        page.append("| Route | Purpose | Takes |\n|---|---|---|")
        page += [
            f"| `{route.method} {route.path}` | {route.purpose} | {route.takes} |"
            for route in sorted(groups[key], key=lambda r: (r.path, r.method))
        ]
        page.append("")
    return "\n".join(page)


def main() -> int:
    """Write the pages; with ``--check`` only say which are out of date (exit code 1)."""
    check = "--check" in sys.argv[1:]
    routes = routes_of(create_app())
    behind = 0
    for language in PAGES:
        page = DOCS / language / "reference" / "http-routes.md"
        text = render(routes, language)
        if check:
            current = page.read_text(encoding="utf-8") == text
            behind += not current
            print(f"{page}: {'current' if current else 'out of date'}")
            continue
        page.write_text(text, encoding="utf-8", newline="\n")
        print(f"{page}: {len(routes)} routes")
    return 1 if behind else 0


if __name__ == "__main__":
    sys.exit(main())
