axum 是一个专注于**易用性（ergonomics）**与**模块化（modularity）**的 Rust HTTP 路由与请求处理库。这一页把官方 crate 文档首页的内容整理成中文，并给出整套中文文档的阅读路线。

:::note 关于本译本
本站是 axum 官方文档的**非官方中文翻译**，基于 crates.io 上最新版本 **axum 0.8.9** 的文档整理（扩展章节另参考官方配套 crate **axum-extra 0.12.6**），快照日期为 2026-12-17。代码示例保留 Rust 原文，仅把注释译成中文；讲解文字为中文。若与英文原文有出入，请以 [docs.rs 官方文档](https://docs.rs/axum/latest/axum/) 为准。
:::

## axum 的核心特性

- 用**无宏（macro-free）**的 API 把请求路由到处理器。
- 用**提取器（extractor）**声明式地解析请求。
- 简单、可预测的**错误处理模型**。
- 用尽量少的样板代码**生成响应**。
- 完整利用 `tower` 和 `tower-http` 生态中的中间件、服务与工具。

最后一点正是 axum 与其他框架最大的不同：axum **没有自己专属的中间件系统**，而是直接使用 `tower::Service`。这意味着超时、tracing、压缩、鉴权等能力你都可以直接拿来用，而且同一套中间件还能复用到用 `hyper` 或 `tonic` 编写的应用里。

:::tip 和 tokio / hyper 的关系
axum 为 `tokio` 和 `hyper` 而设计。运行时与传输层的无关性目前不是它的目标——所以直接用 tokio 即可，不必纠结“换运行时”。
:::

## 第一个 axum 程序

```rust title="src/main.rs"
use axum::{
    routing::get,
    Router,
};

#[tokio::main]
async fn main() {
    // 构建应用，只注册一条路由
    let app = Router::new().route("/", get(|| async { "Hello, World!" }));

    // 用 hyper 运行应用，监听所有网卡的 3000 端口
    let listener = tokio::net::TcpListener::bind("0.0.0.0:3000").await.unwrap();
    axum::serve(listener, app).await.unwrap();
}
```

:::warn 注意 tokio 的 feature
使用 `#[tokio::main]` 需要启用 tokio 的 `macros` 和 `rt-multi-thread` feature（或者直接用 `full`）：

```bash
cargo add tokio --features macros,rt-multi-thread
```
:::

## 需要哪些依赖

```toml title="Cargo.toml"
[dependencies]
axum = "0.8"
tokio = { version = "1", features = ["full"] }
tower = "0.5"
```

- `tokio` 的 `full` feature 不是必须的，但最省事。
- `tower` 也不是严格必需，但在测试时很有用（见[测试](testing.html)一章）。

## 一张图看懂请求流程

```text
请求 Request
   │
   ▼
Router ── 按「路径 + HTTP 方法」匹配 ──▶ 找到对应 Handler
   │                                          │
   │  （中间件由 tower::Service 提供，          │ 提取器按参数顺序运行
   │    可挂在 Router / 路由 / 单个处理器上）    │ 业务逻辑在这里
   │                                          ▼
   │                                   IntoResponse → 响应 Response
   ▼
响应回到客户端
```

对应到五个核心概念：

| 概念 | 作用 | 详解章节 |
|---|---|---|
| **Router（路由器）** | 把路径和方法映射到处理器或服务 | [第 02 章 路由](routing.html) |
| **Handler（处理器）** | 承载业务逻辑的 `async` 函数 | [第 03 章 处理器](handler.html) |
| **Extractor（提取器）** | 从请求中取出路径参数、查询串、JSON、状态等 | [第 04 章 提取器](extract.html) |
| **IntoResponse（响应）** | 任何能转换成响应的类型都可以直接返回 | [第 05 章 响应](response.html) |
| **中间件（tower）** | 在请求前后插入通用逻辑 | [第 07 章 中间件](middleware.html) |

## 路由长什么样

`Router` 用来决定「哪个路径交给哪个服务处理」：

```rust
use axum::{Router, routing::get};

// 我们的路由器
let app = Router::new()
    .route("/", get(root))
    .route("/foo", get(get_foo).post(post_foo))
    .route("/foo/bar", get(foo_bar));

// 对应的处理函数
async fn root() {}
async fn get_foo() {}
async fn post_foo() {}
async fn foo_bar() {}
```

在 axum 中，**处理器（handler）**就是接受零个或多个「提取器」参数、并返回一个可以转换成响应的值的 `async` 函数。应用逻辑就写在处理器里，axum 应用本质上是在处理器之间做路由。

## 提取器长什么样

提取器是实现了 `FromRequest` 或 `FromRequestParts` 的类型，让你把请求「拆」成处理器需要的部分：

```rust
use axum::extract::{Path, Query, Json};
use std::collections::HashMap;

// `Path` 给出路径参数，并帮你反序列化
async fn path(Path(user_id): Path<u32>) {}

// `Query` 给出查询参数，并帮你反序列化
async fn query(Query(params): Query<HashMap<String, String>>) {}

// 缓冲请求体，并把 JSON 反序列化为 `serde_json::Value`。
// `Json` 支持任何实现了 `serde::Deserialize` 的类型。
async fn json(Json(payload): Json<serde_json::Value>) {}
```

## 响应长什么样

任何实现了 `IntoResponse` 的类型都可以从处理器返回：

```rust
use axum::{
    body::Body,
    routing::get,
    response::Json,
    Router,
};
use serde_json::{Value, json};

// `&'static str` 会变成 `200 OK`，并带 `content-type: text/plain; charset=utf-8`
async fn plain_text() -> &'static str {
    "foo"
}

// `Json` 的 content-type 是 `application/json`，适用于任何实现了 `serde::Serialize` 的类型
async fn json() -> Json<Value> {
    Json(json!({ "data": 42 }))
}

let app = Router::new()
    .route("/plain_text", get(plain_text))
    .route("/json", get(json));
```

## 错误处理与中间件

- **错误处理**：axum 希望错误处理模型简单且可预测——把错误转成响应很简单，并且保证所有错误都会被处理。详见[第 06 章](error-handling.html)。
- **中间件**：有多种写法，从 `middleware::from_fn` 到直接实现 `tower::Service` 都可以。详见[第 07 章](middleware.html)。

## 在处理器之间共享状态

数据库连接池、配置、第三方客户端等状态常常需要在多个处理器之间共享。常见做法有四种：

1. 用 `State` 提取器（**最推荐**，类型安全）
2. 用 request extensions（`Extension` 层）
3. 用闭包捕获
4. 用 task-local 变量

最简单的是 `State`：

```rust
use axum::{
    extract::State,
    routing::get,
    Router,
};
use std::sync::Arc;

struct AppState {
    // ...
}

let shared_state = Arc::new(AppState { /* ... */ });

let app = Router::new()
    .route("/", get(handler))
    .with_state(shared_state);

async fn handler(
    State(state): State<Arc<AppState>>,
) {
    // ...
}
```

状态在每个请求到来时都会被 `clone` 一次，所以通常用 `Arc` 包起来（如果每个字段本身就很便宜地可克隆，也可以直接给结构体 `#[derive(Clone)]`）。想了解四种方式的完整对比、子状态 `FromRef` 和 `Router<S>` 类型参数，请看[第 08 章 共享状态](state.html)。

:::tip 给库作者
如果你想为自己的库提供 `FromRequest`、`FromRequestParts` 或 `IntoResponse` 的实现，请尽量依赖 `axum-core` 而不是 `axum`——`axum-core` 只包含核心类型和 trait，更不容易出现破坏性变更。
:::

## 功能开关（Feature flags）

axum 用一组 feature 来减少不必要的依赖和编译量。带 ✔ 的为默认开启：

| 名称 | 作用 | 默认开启 |
|---|---|---|
| `http1` | 启用 hyper 的 `http1` 支持 | ✔ |
| `http2` | 启用 hyper 的 `http2` 支持 | |
| `json` | 启用 `Json` 类型及相关便利功能 | ✔ |
| `macros` | 启用可选的工具宏（如 `debug_handler`） | |
| `matched-path` | 记录每个请求的路由匹配路径与 `MatchedPath` 提取器 | ✔ |
| `multipart` | 启用 `Multipart` 解析 `multipart/form-data` | |
| `original-uri` | 记录原始 URI 与 `OriginalUri` 提取器 | ✔ |
| `tokio` | 把 tokio 作为依赖，启用 `axum::serve`、`SSE`、`connect_info` 等 | ✔ |
| `tower-log` | 启用 `tower` 的 `log` feature | ✔ |
| `tracing` | 记录内置提取器的拒绝（rejection）日志 | |
| `ws` | 通过 `extract::ws` 支持 WebSocket | |
| `form` | 启用 `Form` 提取器 | ✔ |
| `query` | 启用 `Query` 提取器 | ✔ |

## 文档地图与阅读顺序

推荐按下面的顺序学习：

1. **[路由](routing.html)** — 先知道请求怎么被分发给不同的处理器。
2. **[处理器](handler.html)** — 理解一个合法的 handler 需要满足什么条件。
3. **[提取器](extract.html)** — 学会从请求里取数据，这是写得最多、也最容易踩坑的部分。
4. **[响应](response.html)** — 学会组合状态码、响应头和响应体。
5. **[错误处理](error-handling.html)** — 理解为什么 axum 要求服务是“不可能出错”的。
6. **[中间件](middleware.html)** — 用 tower 生态做鉴权、日志、超时等通用逻辑。
7. **[共享状态](state.html)** — 把连接池、配置和应用状态接进来。
8. **[启动服务](serve.html)** 与 **[测试](testing.html)** — 把应用跑起来并写测试。
9. **[WebSocket](websocket.html)**、**[SSE](sse.html)**、**[Multipart](multipart.html)** — 三个实战里最常遇到的进阶专题：全双工长连接、服务器单向推送、文件上传。
10. **[axum-extra 扩展库](axum-extra.html)** — 官方配套 crate：类型化请求头、Cookie、类型安全路由、统一拒绝格式等。
11. **[术语与译本说明](glossary.html)** — 遇到不熟的术语随时回来查。

:::tip 先学什么、后学什么
第 01–10 章是核心内容，建议按顺序读。第 11–14 章的进阶专题彼此独立，可以等用到时再翻：WebSocket 和 SSE 都属于「长连接响应」，Multipart 属于「读取请求体」的特殊形态，axum-extra 则是对前面各章能力的补充。第 11–14 章涉及的文件如需在代码里使用，记得在 `Cargo.toml` 打开对应的 feature（`ws`、`multipart`，或给 `axum-extra` 开启相应 feature）。
:::

也可以直接参考官方源码里的示例仓库：`tokio-rs/axum` 的 `examples/` 目录展示了如何把所有部件组合起来。

:::quote 版权说明
axum 采用 MIT 许可。本中文站点的内容是针对 axum 官方文档的翻译与整理，原文版权归 axum 作者所有；本站样式与结构为自制，仅供学习交流使用。
:::
