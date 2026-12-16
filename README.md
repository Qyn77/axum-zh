# axum 中文学习站

[axum](https://github.com/tokio-rs/axum) 官方文档（0.8.9）的非官方简体中文翻译与整理，共 15 章，纯静态页面，可离线阅读。

> 在线阅读：<https://qyn77.github.io/axum-zh/>
>
> 本译本仅供学习交流使用。axum 与 axum-extra 采用 MIT 许可，原文版权归 axum 作者所有；若译文与英文原文有出入，请以 [docs.rs 官方文档](https://docs.rs/axum/latest/axum/) 为准。

## 内容

- **开始**：01 首页与总览
- **核心概念**：02 路由 · 03 处理器 · 04 提取器 · 05 响应 · 06 错误处理 · 07 中间件 · 08 共享状态
- **运行与测试**：09 启动服务 · 10 测试
- **进阶专题**：11 WebSocket · 12 SSE 服务器推送 · 13 Multipart 文件上传 · 14 axum-extra 扩展库
- **附录**：15 术语与译本说明

站点功能：深浅色主题切换、全站离线搜索（`/` 聚焦）、本页目录滚动高亮、代码一键复制、Rust 语法高亮、响应式布局。

## 本地阅读

直接双击打开 `index.html` 即可，无需联网或启动服务。

也可以起一个本地静态服务器：

```bash
python3 -m http.server 8000
# 然后浏览器访问 http://127.0.0.1:8000/
```

## 目录结构

```text
.
├── index.html / routing.html / ...   # 构建产物（可直接部署的静态页面）
├── assets/                           # 样式、交互脚本、搜索索引
├── src/pages/*.md                    # 各章中文源稿（Markdown）
└── tools/build.py                    # 把 src/pages 构建为静态站点的脚本
```

## 修改与重新构建

内容源稿位于 `src/pages/`，新增或修改章节后运行：

```bash
python3 tools/build.py
```

脚本会重新生成全部 HTML 页面以及 `assets/search-index.js`（搜索索引）。章节配置（标题、分组、原文链接）在 `tools/build.py` 的 `PAGES` 与 `GROUPS` 中维护。

## 部署（GitHub Pages）

仓库根目录即站点根目录，已通过 GitHub Pages 从 `main` 分支根路径发布。重新构建后提交并推送即可自动更新：

```bash
python3 tools/build.py
git add -A
git commit -m "docs: update"
git push
```

## 许可

- axum / axum-extra：Copyright © axum 作者，[MIT License](https://github.com/tokio-rs/axum/blob/main/LICENSE)
- 本站译文与页面样式：仅供学习交流，保留原作者版权。
