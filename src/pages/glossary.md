这一页收尾：统一术语对照、翻译约定、原文出处与版权说明。学习过程中遇到不确定的词，可以随时回到这里查。

## 术语对照表

| 英文 | 中文译名 | 说明 |
|---|---|---|
| Router | 路由器 | `axum::Router`，把路径映射到处理器/服务 |
| routing | 路由 | 也指 `axum::routing` 模块 |
| route | 路由（条目） | `router.route(path, method_router)` 注册的一条规则 |
| MethodRouter | 方法路由器 | `get(...)`、`post(...)` 等返回的类型，负责按 HTTP 方法分发 |
| handler | 处理器 | 实现 `Handler` 的 `async fn` |
| extractor | 提取器 | 实现 `FromRequest` 或 `FromRequestParts` 的类型 |
| extraction | 提取 | 提取器从请求中取数据的过程 |
| rejection | 拒绝（类型） | 提取失败时返回的错误类型，实现了 `IntoResponse` |
| response | 响应 | 实现了 `IntoResponse` 的类型，或 `http::Response` |
| middleware | 中间件 | 基于 `tower::Service` / `tower::Layer` 的通用逻辑 |
| layer | 层 | `tower::Layer`；也指用 `.layer()` 添加中间件 |
| service | 服务 | `tower::Service`，接收请求、产生响应 |
| state | 状态 | 跨请求共享的数据，常用 `State` 提取器访问 |
| substate | 子状态 | 用 `FromRef` 从应用状态中提取出的部分状态 |
| extension | 扩展 | request/response 的 extensions 机制，常配合 `Extension` 使用 |
| fallback | 回退 | 没有路由匹配时调用的处理器 |
| nest | 嵌套 | 用 `Router::nest` 把路由器挂到某个路径前缀下 |
| merge | 合并 | 用 `Router::merge` 合并两个路由器的路径与 fallback |
| capture | 捕获 | 路径参数，如 `/{id}` 中的 `id` |
| wildcard | 通配符 | `/{*rest}`，匹配剩余所有路径段 |
| backpressure | 背压 | 服务尚未就绪时向上游施加流控的机制 |
| graceful shutdown | 优雅关闭 | 停止接收新连接并等待在途请求完成 |
| infallible | 不会失败的 | Rust 的 `Infallible` 类型，表示不可能发生的错误 |
| blanked implementation | blanket 实现（通用实现） | 对满足某些约束的所有类型统一实现 trait |
| WebSocket | WebSocket | 基于 HTTP 握手升级的全双工通信协议；axum 支持见[第 11 章](websocket.html) |
| upgrade | 升级 | 从 HTTP 连接切换到 WebSocket 协议的过程，`WebSocketUpgrade::on_upgrade` 负责完成 |
| subprotocol | 子协议 | WebSocket 握手时通过 `Sec-WebSocket-Protocol` 协商的上层协议，如 `graphql-ws` |
| SSE / Server-Sent Events | 服务器发送事件 | 基于 HTTP 长连接的服务器单向文本推送协议；见[第 12 章](sse.html) |
| keep-alive | 保活 | 长连接空闲时定期发送的探测或注释消息，防止被中间层断开 |
| multipart / multipart/form-data | 多部分表单 | 带 boundary 分隔的请求体格式，常用于文件上传；见[第 13 章](multipart.html) |
| boundary | 边界 | multipart 请求体中分隔各个字段的随机字符串 |
| field | 字段 | multipart 请求体中的一段（一个表单项或一个文件） |
| cookie jar | Cookie 容器 | axum-extra 中管理 Cookie 读写的提取器（`CookieJar` 等） |
| NDJSON / JSON Lines | 换行分隔 JSON | 每行一个 JSON 文档的流式格式，对应 `JsonLines` |

## 译本约定

- **代码保持原样**：除注释外，所有 Rust 代码保留英文原文，方便你对照官方文档和搜索结果。代码中的注释已翻译成中文。
- **术语统一**：handler 一律译作「处理器」，extractor 一律译作「提取器」，rejection 译作「拒绝」；首次出现时通常附英文原文。
- **章节编号**：本站把内容重新组织为 15 章，与官方文档不是一一对应的编号关系；每页右上角都有「原文」链接，可跳转到对应的 docs.rs 页面。
- **省略与合并**：官方 rustdoc 里的 API 列表（Structs / Traits / Functions 索引）没有逐条搬过来；同一主题分散在多个页面的说明（例如 `middleware.md`、`from_fn` 文档、`State` 结构体文档）被合并到对应章节。
- **编译失败示例**：标有「编译失败示例」的代码故意无法通过编译，用来演示错误写法；其他 Rust 代码原则上都可以作为独立片段参考（部分代码省略了 `use` 或上下文，需要你自行补全）。

:::note 本站不是官方文档
本站是个人学习用途的**非官方中文翻译**，与 axum 项目、Tokio 团队以及 docs.rs 均无隶属关系。译文可能存在理解偏差或过期内容。
:::

## 版本与原文出处

- **对应 axum 版本**：0.8.9（crates.io 最新稳定版，查询日期 2026-12-17）
- **对应 axum-extra 版本**：0.12.6（crates.io 最新稳定版，查询日期 2026-12-17）
- **快照日期**：2026-12-17
- **原文来源**：docs.rs 上 axum 与 axum-extra 最新版文档、`tokio-rs/axum` 仓库的文档源文件（`axum/src/docs/`、`axum/src/extract/ws.rs`、`axum/src/response/sse.rs`、`axum/src/extract/multipart.rs`、`axum-extra/src/`）以及 `examples/` 下的示例代码
- **官方文档入口**：[https://docs.rs/axum/latest/axum/](https://docs.rs/axum/latest/axum/)
- **官方仓库**：[https://github.com/tokio-rs/axum](https://github.com/tokio-rs/axum)
- **官方示例**：[https://github.com/tokio-rs/axum/tree/main/examples](https://github.com/tokio-rs/axum/tree/main/examples)

各章对应的原文页面：

| 章节 | 原文页面 |
|---|---|
| 01 首页与总览 | [axum crate 文档首页](https://docs.rs/axum/latest/axum/index.html) |
| 02 路由 | [axum::routing](https://docs.rs/axum/latest/axum/routing/index.html)、[Router](https://docs.rs/axum/latest/axum/struct.Router.html) |
| 03 处理器 | [axum::handler](https://docs.rs/axum/latest/axum/handler/index.html) |
| 04 提取器 | [axum::extract](https://docs.rs/axum/latest/axum/extract/index.html) |
| 05 响应 | [axum::response](https://docs.rs/axum/latest/axum/response/index.html) |
| 06 错误处理 | [axum::error_handling](https://docs.rs/axum/latest/axum/error_handling/index.html) |
| 07 中间件 | [axum::middleware](https://docs.rs/axum/latest/axum/middleware/index.html) |
| 08 共享状态 | [State](https://docs.rs/axum/latest/axum/extract/struct.State.html)、[FromRef](https://docs.rs/axum/latest/axum/extract/trait.FromRef.html) |
| 09 启动服务 | [axum::serve](https://docs.rs/axum/latest/axum/serve/index.html)、[fn serve](https://docs.rs/axum/latest/axum/fn.serve.html) |
| 10 测试 | [examples/testing](https://github.com/tokio-rs/axum/blob/main/examples/testing/src/main.rs) |
| 11 WebSocket | [axum::extract::ws](https://docs.rs/axum/latest/axum/extract/ws/index.html)、[examples/websockets](https://github.com/tokio-rs/axum/blob/main/examples/websockets/src/main.rs)、[examples/chat](https://github.com/tokio-rs/axum/blob/main/examples/chat/src/main.rs) |
| 12 SSE | [axum::response::sse](https://docs.rs/axum/latest/axum/response/sse/index.html)、[examples/sse](https://github.com/tokio-rs/axum/blob/main/examples/sse/src/main.rs) |
| 13 Multipart | [axum::extract::Multipart](https://docs.rs/axum/latest/axum/extract/struct.Multipart.html)、[axum::extract::multipart](https://docs.rs/axum/latest/axum/extract/multipart/index.html) |
| 14 axum-extra | [axum_extra crate 文档](https://docs.rs/axum-extra/latest/axum_extra/) |

## 官方文档模块地图

官方 crate 文档首页列出的模块，和本站章节的对应关系：

| 官方模块 | 内容 | 本站章节 |
|---|---|---|
| `axum::body` | HTTP 请求体 / 响应体工具 | 未单独成章（涉及 `Bytes`、`Body` 时在各章说明） |
| `axum::error_handling` | 错误处理模型与工具 | [第 06 章](error-handling.html) |
| `axum::extract` | 提取数据的类型和 trait | [第 04 章](extract.html)、[第 08 章](state.html)、[第 11 章](websocket.html)、[第 13 章](multipart.html) |
| `axum::extract::ws` | WebSocket 升级与消息收发（需 `ws` feature） | [第 11 章](websocket.html) |
| `axum::extract::multipart` | `Multipart` 解析（需 `multipart` feature） | [第 13 章](multipart.html) |
| `axum::handler` | 处理器相关 trait 与类型 | [第 03 章](handler.html) |
| `axum::middleware` | 编写中间件的工具 | [第 07 章](middleware.html) |
| `axum::response` | 生成响应的类型和 trait | [第 05 章](response.html) |
| `axum::response::sse` | Server-Sent Events 响应 | [第 12 章](sse.html) |
| `axum_extra` | 官方配套扩展 crate（独立发布） | [第 14 章](axum-extra.html) |
| `axum::routing` | 路由 | [第 02 章](routing.html) |
| `axum::serve` | 运行服务（需 `tokio` feature） | [第 09 章](serve.html) |
| `axum::test_helpers` | 内部测试辅助（私有模块，不面向用户） | 测试请参考[第 10 章](testing.html) |

其他顶层条目：`Error`（axum 使用时的错误类型）、`Extension`、`Form`（`form` feature）、`Json`（`json` feature）、`Router`；trait：`RequestExt`、`RequestPartsExt`、`ServiceExt`；函数：`serve`；类型别名：`BoxError`；属性宏：`debug_handler`、`debug_middleware`（需 `macros` feature）。

## feature flags 速查

| feature | 默认 | 作用 |
|---|---|---|
| `http1` | ✔ | hyper 的 HTTP/1 支持 |
| `http2` | | hyper 的 HTTP/2 支持 |
| `json` | ✔ | `Json` 提取器/响应 |
| `form` | ✔ | `Form` 提取器/响应 |
| `query` | ✔ | `Query` 提取器 |
| `matched-path` | ✔ | `MatchedPath` 提取器 |
| `original-uri` | ✔ | `OriginalUri` 提取器 |
| `tokio` | ✔ | `axum::serve`、`SSE`、`connect_info` 等 |
| `tower-log` | ✔ | tower 的 `log` feature |
| `macros` | | `debug_handler`、`debug_middleware` 等宏 |
| `multipart` | | `Multipart` 提取器 |
| `tracing` | | 内置提取器拒绝日志 |
| `ws` | | WebSocket 支持（`extract::ws`） |

## 版权与许可

- **axum**：Copyright © axum 作者，采用 [MIT 许可证](https://github.com/tokio-rs/axum/blob/main/LICENSE)。
- **本中文文档**：是对 axum 官方文档（同样以 MIT 许可发布）的中文翻译与重新编排，属于衍生作品，保留原作者版权；仅供学习交流使用。
- **axum-extra**：与 axum 同仓，Copyright © axum 作者，同样采用 MIT 许可。
- 页面样式、导航与搜索脚本为本站点自制，不复制 docs.rs 的页面设计。

:::tip 如何使用本站
- 双击 `index.html` 即可离线浏览，无需联网、无需启动服务器。
- 左侧搜索框可以搜索全站正文；按 `/` 可快速聚焦搜索框。
- 右上角的主题按钮可切换浅色 / 深色；按 `Ctrl/Cmd + P` 可直接打印成 PDF。
- 每页右侧有本页目录，阅读长章节时方便跳转。
:::

## 接下来可以去哪

- 跟着官方示例动手写一遍：从 `examples/hello-world` 开始；
- 遇到编译错误先看[处理器：调试处理器的类型错误](handler.html)；
- 对 `tower` 感兴趣可以读 tower 官方指南，理解 `Service`、`Layer` 和 `ServiceBuilder`，axum 的中间件就全通了；
- axum 之外常用搭配：`tower-http`（中间件）、`axum-extra`（额外提取器/响应类型，见[第 14 章](axum-extra.html)）、`tracing`（日志与链路追踪）、`sqlx` / `sea-orm`（数据库）。
- 需要长连接和流式输出时，按场景选择 [WebSocket](websocket.html)、[SSE](sse.html) 或 [Multipart](multipart.html) 三章；所有官方示例都在 [tokio-rs/axum/examples](https://github.com/tokio-rs/axum/tree/main/examples) 里。
