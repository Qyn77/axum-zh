#!/usr/bin/env python3
"""把 src/pages/*.md 构建为 axum-zh 静态中文文档站。

用法：python3 tools/build.py
"""
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "pages"
VERSION = "0.8.9"
SNAPSHOT = "2026-12-17"
SITE = "axum 中文学习站"
DOCS = "https://docs.rs/axum/latest/axum"

GROUPS = [
    ("开始", ["index"]),
    ("核心概念", ["routing", "handler", "extract", "response", "error-handling", "middleware", "state"]),
    ("运行与测试", ["serve", "testing"]),
    ("进阶专题", ["websocket", "sse", "multipart", "axum-extra"]),
    ("附录", ["glossary"]),
]

PAGES = [
    dict(
        slug="index", no="01", nav="首页与总览", group="开始",
        title="axum 中文学习站", en="Crate axum · 总览",
        lede="以人体工学与模块化为核心的 Rust HTTP 路由与请求处理库。这一页是整套中文文档的起点。",
        source=f"{DOCS}/index.html",
    ),
    dict(
        slug="routing", no="02", nav="路由", group="核心概念",
        title="路由", en="axum::routing · Router",
        lede="把不同的路径和方法映射到对应的处理器或服务：静态路径、路径参数、通配符、嵌套、合并与回退。",
        source=f"{DOCS}/routing/index.html",
    ),
    dict(
        slug="handler", no="03", nav="处理器", group="核心概念",
        title="处理器", en="axum::handler · Handler",
        lede="处理器是承载业务逻辑的 async 函数：接收若干提取器，返回一个可以变成响应的值。",
        source=f"{DOCS}/handler/index.html",
    ),
    dict(
        slug="extract", no="04", nav="提取器", group="核心概念",
        title="提取器", en="axum::extract · Extractors",
        lede="从请求里取出处理器需要的数据：路径参数、查询串、JSON 请求体、请求头、共享状态，以及如何自己写一个提取器。",
        source=f"{DOCS}/extract/index.html",
    ),
    dict(
        slug="response", no="05", nav="响应", group="核心概念",
        title="响应", en="axum::response · IntoResponse",
        lede="任何实现了 IntoResponse 的类型都能从处理器返回；学会用元组组合状态码、响应头与响应体。",
        source=f"{DOCS}/response/index.html",
    ),
    dict(
        slug="error-handling", no="06", nav="错误处理", group="核心概念",
        title="错误处理", en="axum::error_handling",
        lede="axum 用类型系统保证每个请求一定有响应：Infallible、可失败的 Service，以及 HandleErrorLayer。",
        source=f"{DOCS}/error_handling/index.html",
    ),
    dict(
        slug="middleware", no="07", nav="中间件", group="核心概念",
        title="中间件", en="axum::middleware · tower",
        lede="axum 不自造中间件体系，而是直接复用 tower：从最简单的 from_fn 到完整的 tower::Service 实现。",
        source=f"{DOCS}/middleware/index.html",
    ),
    dict(
        slug="state", no="08", nav="共享状态", group="核心概念",
        title="共享状态", en="State · FromRef · Router&lt;S&gt;",
        lede="把数据库连接池、配置等状态共享给处理器：State 提取器、子状态、request extensions、闭包捕获与 task-local 变量。",
        source=f"{DOCS}/extract/struct.State.html",
    ),
    dict(
        slug="serve", no="09", nav="启动服务", group="运行与测试",
        title="启动服务", en="axum::serve",
        lede="用 tokio 监听端口并运行应用：绑定地址、优雅关闭、连接信息，以及 serve 的返回值说明。",
        source=f"{DOCS}/serve/index.html",
    ),
    dict(
        slug="testing", no="10", nav="测试", group="运行与测试",
        title="测试", en="Testing axum apps · tower::Service",
        lede="把 Router 当普通 tower Service 来调用，不必真的起 HTTP 服务器，也能写出稳定、快速的集成测试。",
        source="https://github.com/tokio-rs/axum/blob/main/examples/testing/src/main.rs",
    ),
    dict(
        slug="websocket", no="11", nav="WebSocket", group="进阶专题",
        title="WebSocket",
        en="axum::extract::ws · WebSocket",
        lede="在 HTTP 握手上建立全双工长连接：升级流程、Message 收发、并发读写、子协议协商，以及一个广播聊天室示例。",
        source=f"{DOCS}/extract/ws/index.html",
    ),
    dict(
        slug="sse", no="12", nav="SSE 服务器推送", group="进阶专题",
        title="Server-Sent Events（SSE）",
        en="axum::response::sse · Sse / Event / KeepAlive",
        lede="用普通 HTTP 长连接做服务器到客户端的单向推送：构造事件流、事件字段、保活、断线清理，以及和 WebSocket 的取舍。",
        source=f"{DOCS}/response/sse/index.html",
    ),
    dict(
        slug="multipart", no="13", nav="Multipart 文件上传", group="进阶专题",
        title="Multipart 文件上传",
        en="axum::extract::Multipart · multipart/form-data",
        lede="解析表单文件与混合字段：Field 读取、流式落盘、默认 2MB 限制的调整、错误状态码，以及和 axum-extra 版本的差异。",
        source=f"{DOCS}/extract/struct.Multipart.html",
    ),
    dict(
        slug="axum-extra", no="14", nav="axum-extra 扩展库", group="进阶专题",
        title="axum-extra 扩展库",
        en="axum-extra 0.12.6 · 官方配套 crate",
        lede="按需开启的官方扩展：TypedHeader、Cookie、Either、WithRejection、Cached、JsonLines、TypedPath 与常用响应工具。",
        source="https://docs.rs/axum-extra/latest/axum_extra/",
    ),
    dict(
        slug="glossary", no="15", nav="术语与译本说明", group="附录",
        title="术语与译本说明", en="Glossary &amp; Colophon",
        lede="统一术语对照、功能开关列表、原文出处与版权说明。",
        source=f"{DOCS}/index.html",
    ),
]

LANG_LABEL = {
    "rust": "Rust", "toml": "TOML", "bash": "Shell", "sh": "Shell",
    "text": "文本", "not_rust": "编译错误 / 输出", "json": "JSON", "html": "HTML",
}

CALLOUT_DEFAULT = {"tip": "小贴士", "warn": "注意", "note": "说明", "quote": "原文摘录", "danger": "当心"}


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def inline(text: str) -> str:
    stashed = []

    def stash_code(m):
        stashed.append(html.escape(m.group(1)))
        return f"\x00{len(stashed) - 1}\x00"

    text = re.sub(r"`([^`]+)`", stash_code, text)
    text = esc(text)

    def repl_link(m):
        label = m.group(1)
        url = html.unescape(m.group(2))
        attrs = ' target="_blank" rel="noopener"' if url.startswith("http") else ""
        return f'<a href="{html.escape(url, quote=True)}"{attrs}>{label}</a>'

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", repl_link, text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", text)

    for i, c in enumerate(stashed):
        text = text.replace(f"\x00{i}\x00", f"<code>{c}</code>")
    return text


def parse_info(info: str):
    title = None
    m = re.search(r'title="([^"]+)"', info)
    if m:
        title = m.group(1)
        info = info.replace(m.group(0), "")
    lang = info.strip().split()[0] if info.strip() else ""
    lang = lang.split(",")[0]
    return lang, title


def code_block(lang: str, title, code: str) -> str:
    label = title or LANG_LABEL.get(lang, lang.upper() if lang else "TEXT")
    cls = f' class="language-{lang}"' if lang else ""
    return (
        '<figure class="code">'
        f'<figcaption class="code-head"><span class="code-lang">{esc(label)}</span>'
        '<button class="copy-btn" type="button">复制</button></figcaption>'
        f"<pre><code{cls}>{html.escape(code)}</code></pre>"
        "</figure>"
    )


def split_row(row: str):
    row = row.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [c.strip() for c in row.split("|")]


def render_table(rows) -> str:
    if len(rows) < 2:
        return ""
    head = split_row(rows[0])
    body = [split_row(r) for r in rows[2:]]
    out = ['<div class="table-wrap"><table><thead><tr>']
    out += [f"<th>{inline(c)}</th>" for c in head]
    out.append("</tr></thead><tbody>")
    for r in body:
        out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def render_list(items) -> str:
    stack = []
    out = []
    for raw in items:
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", raw)
        if not m:
            continue
        indent = len(m.group(1))
        tag = "ol" if m.group(2)[0].isdigit() else "ul"
        content = inline(m.group(3))

        if not stack:
            out.append(f"<{tag}>")
            stack.append({"tag": tag, "level": indent})
        elif indent > stack[-1]["level"]:
            out.append(f"<{tag}>")
            stack.append({"tag": tag, "level": indent})
        else:
            while len(stack) > 1 and indent < stack[-1]["level"]:
                out.append(f"</{stack.pop()['tag']}>")
            if indent < stack[-1]["level"]:
                out.append(f"</{stack.pop()['tag']}>")
                out.append(f"<{tag}>")
                stack.append({"tag": tag, "level": indent})
            elif stack[-1]["tag"] != tag:
                out.append(f"</{stack.pop()['tag']}>")
                out.append(f"<{tag}>")
                stack.append({"tag": tag, "level": indent})
        out.append(f"<li>{content}</li>")
    while stack:
        out.append(f"</{stack.pop()['tag']}>")
    return "".join(out)


class Converter:
    def __init__(self):
        self.n = 0

    def convert(self, text: str) -> str:
        lines = text.replace("\r\n", "\n").split("\n")
        out = []
        para = []
        i = 0

        def flush():
            if para:
                out.append(f"<p>{inline(' '.join(para))}</p>")
                para.clear()

        while i < len(lines):
            line = lines[i]
            s = line.strip()

            if not s:
                flush()
                i += 1
                continue

            if s.startswith("```"):
                flush()
                lang, title = parse_info(s[3:].strip())
                j = i + 1
                buf = []
                while j < len(lines) and not lines[j].strip().startswith("```"):
                    buf.append(lines[j])
                    j += 1
                out.append(code_block(lang, title, "\n".join(buf)))
                i = j + 1
                continue

            if s.startswith(":::"):
                flush()
                spec = s[3:].strip()
                parts = spec.split(" ", 1)
                kind = parts[0] or "note"
                title = parts[1] if len(parts) > 1 else CALLOUT_DEFAULT.get(kind, "提示")
                j = i + 1
                buf = []
                while j < len(lines) and not lines[j].strip().startswith(":::"):
                    buf.append(lines[j])
                    j += 1
                inner = self.convert("\n".join(buf))
                out.append(
                    f'<div class="callout callout-{kind}">'
                    f'<div class="callout-title">{inline(title)}</div>'
                    f'<div class="callout-body">{inner}</div></div>'
                )
                i = j + 1
                continue

            m = re.match(r"^(#{2,4})\s+(.*)$", s)
            if m:
                flush()
                self.n += 1
                level = len(m.group(1))
                hid = f"sec-{self.n}"
                txt = inline(m.group(2).strip())
                out.append(
                    f'<h{level} id="{hid}"><span class="h-text">{txt}</span>'
                    f'<a class="anchor" href="#{hid}" aria-label="本节链接">#</a></h{level}>'
                )
                i += 1
                continue

            if s in ("---", "***"):
                flush()
                out.append("<hr>")
                i += 1
                continue

            if s.startswith("|"):
                flush()
                rows = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append(lines[i].strip())
                    i += 1
                out.append(render_table(rows))
                continue

            if re.match(r"^([-*]|\d+\.)\s+", line):
                flush()
                items = []
                while i < len(lines) and re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
                    items.append(lines[i])
                    i += 1
                out.append(render_list(items))
                continue

            if s.startswith(">"):
                flush()
                buf = []
                while i < len(lines) and lines[i].strip().startswith(">"):
                    buf.append(re.sub(r"^>\s?", "", lines[i].strip()))
                    i += 1
                out.append(f'<blockquote>{self.convert("\n".join(buf))}</blockquote>')
                continue

            para.append(s)
            i += 1

        flush()
        return "\n".join(out)


def strip_tags(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(s)


def build_search_index(fragments):
    entries = []
    for p in PAGES:
        frag = fragments[p["slug"]]
        heads = list(re.finditer(r'<h([23]) id="(sec-\d+)"><span class="h-text">(.*?)</span>', frag))
        for idx, m in enumerate(heads):
            start = m.end()
            end = heads[idx + 1].start() if idx + 1 < len(heads) else len(frag)
            text = strip_tags(frag[start:end])
            text = re.sub(r"\s+", " ", text).strip()
            entries.append({
                "page": f'{p["slug"]}.html',
                "pageTitle": strip_tags(p["title"]),
                "id": m.group(2),
                "h": strip_tags(m.group(3)),
                "text": text[:2600],
            })
    return entries


def sidebar_html(current_slug: str) -> str:
    by_slug = {p["slug"]: p for p in PAGES}
    blocks = []
    for group, slugs in GROUPS:
        blocks.append(f'<div class="nav-group"><div class="nav-group-title">{group}</div><ul class="nav-list">')
        for slug in slugs:
            p = by_slug[slug]
            if slug == current_slug:
                blocks.append(
                    f'<li><a href="{p["slug"]}.html" class="active" aria-current="page">'
                    f'<span class="nav-no">{p["no"]}</span><span>{p["nav"]}</span></a></li>'
                )
            else:
                blocks.append(
                    f'<li><a href="{p["slug"]}.html">'
                    f'<span class="nav-no">{p["no"]}</span><span>{p["nav"]}</span></a></li>'
                )
        blocks.append("</ul></div>")
    return "\n".join(blocks)


def page_html(p, idx, fragments):
    slug = p["slug"]
    frag = fragments[slug]
    prev = PAGES[idx - 1] if idx > 0 else None
    nxt = PAGES[idx + 1] if idx + 1 < len(PAGES) else None

    pager = ['<nav class="pager" aria-label="章节导航">']
    if prev:
        pager.append(
            f'<a class="pager-card prev" href="{prev["slug"]}.html">'
            f'<span class="pager-dir">← 上一章</span><span class="pager-title">{prev["no"]} · {prev["nav"]}</span></a>'
        )
    else:
        pager.append('<span class="pager-placeholder"></span>')
    if nxt:
        pager.append(
            f'<a class="pager-card next" href="{nxt["slug"]}.html">'
            f'<span class="pager-dir">下一章 →</span><span class="pager-title">{nxt["no"]} · {nxt["nav"]}</span></a>'
        )
    pager.append("</nav>")

    title_plain = strip_tags(p["title"])
    home_suffix = " · axum 0.8 中文文档" if slug == "index" else f" · {SITE}"
    page_title = f"{title_plain}{home_suffix}"

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(page_title)}</title>
<meta name="description" content="{html.escape(strip_tags(p['lede']))}">
<script>try{{var q=new URLSearchParams(location.search).get('theme');var t=(q==='light'||q==='dark')?q:localStorage.getItem('axum-zh-theme');if(t==='light'||t==='dark')document.documentElement.dataset.theme=t;}}catch(e){{}}</script>
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
<a class="skip-link" href="#main">跳到正文</a>
<div class="progress" id="progress" aria-hidden="true"></div>
<aside class="sidebar" id="sidebar" aria-label="文档目录">
  <a class="brand" href="index.html">
    <span class="brand-mark" aria-hidden="true">ax</span>
    <span class="brand-text"><strong>axum 中文学习站</strong><small>v{VERSION} 文档快照 · 非官方</small></span>
  </a>
  <div class="search-wrap" id="searchWrap">
    <input id="searchInput" type="search" placeholder="搜索文档…" autocomplete="off" spellcheck="false" aria-label="搜索文档">
    <kbd class="search-kbd">/</kbd>
    <div class="search-results" id="searchResults" hidden></div>
  </div>
  <nav class="nav" aria-label="章节">
{sidebar_html(slug)}
  </nav>
  <div class="sidebar-foot">
    <p>共 {len(PAGES)} 章 · 离线可读</p>
    <p>对应 axum {VERSION}，快照于 {SNAPSHOT}</p>
  </div>
</aside>
<div class="overlay" id="overlay"></div>
<div class="shell">
  <header class="topbar">
    <button class="icon-btn menu-btn" id="menuBtn" type="button" aria-label="打开目录" aria-controls="sidebar" aria-expanded="false"><span></span><span></span><span></span></button>
    <div class="crumb"><span class="crumb-root">axum 中文文档</span><span class="crumb-sep">/</span><span class="crumb-cur">{p['nav']}</span></div>
    <div class="top-actions">
      <a class="top-link" href="{p['source']}" target="_blank" rel="noopener">原文 <span aria-hidden="true">↗</span></a>
      <button class="icon-btn theme-btn" id="themeBtn" type="button" aria-label="切换明暗主题" title="切换明暗主题"><span aria-hidden="true">◐</span></button>
    </div>
  </header>
  <div class="content-grid">
    <main class="main" id="main">
      <article class="prose">
        <div class="page-meta">
          <span class="badge badge-no">第 {p['no']} 章</span>
          <span class="badge badge-soft">axum {VERSION}</span>
          <span class="badge badge-soft">中文翻译</span>
        </div>
        <h1>{p['title']}</h1>
        <p class="page-en">{p['en']}</p>
        <p class="lede">{p['lede']}</p>
{frag}
      </article>
      {''.join(pager)}
      <footer class="site-foot">
        <p><strong>非官方中文翻译</strong> · 原文版权归 axum 作者所有，采用 MIT 许可。本译本仅用于学习交流，内容基于 axum {VERSION} 官方文档（快照日期 {SNAPSHOT}）。</p>
        <p>若英文原文与译文有出入，请以 <a href="{DOCS}/index.html" target="_blank" rel="noopener">docs.rs 官方文档</a> 为准。</p>
      </footer>
    </main>
    <aside class="toc" aria-label="本页目录">
      <div class="toc-inner">
        <div class="toc-title">本页目录</div>
        <nav id="toc"></nav>
      </div>
    </aside>
  </div>
</div>
<script src="assets/search-index.js"></script>
<script src="assets/site.js"></script>
</body>
</html>
"""


def main():
    fragments = {}
    for p in PAGES:
        src = SRC / f'{p["slug"]}.md'
        if not src.exists():
            raise SystemExit(f"缺少源文件：{src}")
        fragments[p["slug"]] = Converter().convert(src.read_text(encoding="utf-8"))

    for idx, p in enumerate(PAGES):
        (ROOT / f'{p["slug"]}.html').write_text(page_html(p, idx, fragments), encoding="utf-8")

    entries = build_search_index(fragments)
    (ROOT / "assets" / "search-index.js").write_text(
        "window.AXUM_SEARCH_INDEX = " + json.dumps(entries, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    print(f"已生成 {len(PAGES)} 个页面，搜索索引 {len(entries)} 条。")


if __name__ == "__main__":
    main()
