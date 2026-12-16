`axum-extra` 是 axum 官方仓库里的配套 crate（`tokio-rs/axum` 的 `axum-extra/` 目录），提供那些「不该塞进核心、但大家迟早会用到」的额外工具：类型化请求头、Cookie、类型安全路由、自定义拒绝、NDJSON、更好的文件下载响应等等。

核心原则是**按需开启**：每个功能都藏在一个 feature 后面，用到哪个开哪个，不用就不增加编译时间。截至本文档快照（2026-12-17），`axum-extra` 最新版本为 **0.12.6**，依赖 `axum ^0.8.9`，与本站所讲的 axum 0.8.9 配套。

## 安装与 feature

```bash
# 只开需要的 feature
cargo add axum-extra --features typed-header,cookie,cookie-private
```

```toml title="Cargo.toml"
[dependencies]
axum = "0.8"
axum-extra = { version = "0.12", features = ["typed-header", "cookie"] }
```

完整的 feature 列表（✔ 表示默认开启）：

| feature | 作用 | 默认 |
|---|---|---|
| `tracing` | 记录内置提取器的拒绝日志 | ✔ |
| `typed-header` | `TypedHeader` 提取器 / 响应（基于 `headers` crate） | |
| `cookie` | `CookieJar` 提取器 | |
| `cookie-signed` | `SignedCookieJar`（签名校验） | |
| `cookie-private` | `PrivateCookieJar`（加密 + 校验） | |
| `cookie-key-expansion` | 启用 `Key::derive_from` | |
| `multipart` | `axum_extra::extract::Multipart` | |
| `cached` | `Cached` 提取器：缓存其他提取器的结果 | |
| `with-rejection` | `WithRejection`：自定义提取失败时的响应 | |
| `optional-path` | `OptionalPath` 提取器 | |
| `json-lines` | `JsonLines` 提取器与响应（NDJSON） | |
| `json-deserializer` | 流式 `JsonDeserializer` | |
| `routing` | `RouterExt` 等路由工具 | |
| `typed-routing` | `TypedPath`、`#[derive(TypedPath)]`（自动启用 `routing`） | |
| `middleware` | `option_layer` 等中间件小工具 | |
| `handler` | 处理器小工具 | |
| `attachment` | `Attachment` 响应：强制作为附件下载 | |
| `file-stream` | `FileStream` 响应：流式文件（支持 Range） | |
| `erased-json` | `ErasedJson`：擦除具体类型的 JSON 响应 | |
| `error-response` | `InternalServerError` 响应 | |
| `async-read-body` | `AsyncReadBody` 请求体 | |
| `protobuf` | `Protobuf` 提取器与响应 | |
| `form`（已弃用） | 旧版 `Form`，axum 0.8 核心已内置 | |
| `query`（已弃用） | 旧版 `Query`，axum 0.8 核心已内置 | |

:::note 和 axum 的关系
`axum-extra` 的可选 feature 很多，但全部是「锦上添花」。刚开始学的时候完全可以不碰它，把[核心概念](routing.html)和[共享状态](state.html)吃透更重要。等你真正需要类型化请求头、Cookie 或类型安全路由时，再回来按需开启对应 feature 即可。
:::

## 模块地图

| 模块 | 内容 |
|---|---|
| `axum_extra::extract` | 额外提取器：`CookieJar`、`PrivateCookieJar`、`SignedCookieJar`、`Cached`、`WithRejection`、`OptionalPath`、`JsonDeserializer`、`Query`、`Form` |
| `axum_extra::typed_header` | `TypedHeader`，并从 `headers` crate 重导出 `headers` 模块 |
| `axum_extra::either` | `Either`、`Either3` … `Either8`：合并多个提取器或响应类型 |
| `axum_extra::response` | `Attachment`、`FileStream`、`ErasedJson`、`InternalServerError`、`JavaScript` / `Css` / `Wasm` 等 MIME 响应 |
| `axum_extra::routing` | `TypedPath`、`RouterExt`、`vpath!`、`Resource` |
| `axum_extra::middleware` | `option_layer`（按 Option 条件挂载中间件） |
| `axum_extra::json_lines` | `JsonLines`：换行分隔 JSON（NDJSON）的提取器和响应 |
| `axum_extra::protobuf` | `Protobuf` 提取器与响应 |
| `axum_extra::body` | `AsyncReadBody` 等额外请求体 |
| `axum_extra::handler` | 额外的处理器工具 |

下面挑最常用的几块逐一介绍。

## `TypedHeader`：类型化请求头

axum 核心的 `HeaderMap` 提取器拿到的是字符串 Map，要自己解析成 `u16`、时间、`Authorization` 等类型。开启 `typed-header` feature 后，`TypedHeader<T>` 可以直接把请求头解码成 `headers` crate 里的强类型：

```rust
use axum::{
    routing::get,
    Router,
};
use axum_extra::{
    TypedHeader,
    headers::{UserAgent, Authorization, Bearer},
};

async fn handler(
    TypedHeader(user_agent): TypedHeader<UserAgent>,
    TypedHeader(auth): TypedHeader<Authorization<Bearer>>,
) {
    println!("浏览器：{}", user_agent.as_str());
    println!("Token：{}", auth.token());
}

let app = Router::new().route("/", get(handler));
```

它也能反过来作为响应的一部分，自动设置对应的响应头：

```rust
use axum::response::IntoResponse;
use axum_extra::TypedHeader;
use axum_extra::headers::ContentType;

async fn handler() -> (TypedHeader<ContentType>, &'static str) {
    (TypedHeader(ContentType::text_utf8()), "Hello, World!")
}
```

可选请求头用 `Option<TypedHeader<...>>` 提取——`Option` 对实现了 `OptionalFromRequestParts` 的提取器是透明的：

```rust
use axum_extra::{TypedHeader, headers::UserAgent};

async fn handler(user_agent: Option<TypedHeader<UserAgent>>) {
    let ua = user_agent
        .map(|TypedHeader(ua)| ua.to_string())
        .unwrap_or_else(|| "未知浏览器".to_string());
    println!("{ua}");
}
```

请求头缺失或格式错误时返回 `TypedHeaderRejection`（400 或 401 等，取决于具体头部类型）。常用的类型包括：`UserAgent`、`Accept`、`ContentType`、`Authorization<Bearer>`、`Cookie`、`Host`、`Origin`、`Referer` 等，完整列表见 `headers` crate 文档。

## Cookie：`CookieJar`、`SignedCookieJar`、`PrivateCookieJar`

Cookie 的完整生命周期都在这三个提取器里：**从请求里解析 `Cookie` 头，并把修改写回 `Set-Cookie` 响应头**。

三个类型对应三种安全级别：

| 类型 | 需要的 feature | 用途 | 安全保证 |
|---|---|---|---|
| `CookieJar` | `cookie` | 普通 Cookie：会话 ID、主题偏好等 | **无**：客户端可以任意篡改 |
| `SignedCookieJar` | `cookie-signed` | 需要防篡改但不介意明文的值 | HMAC 签名校验，**内容仍以明文传输** |
| `PrivateCookieJar` | `cookie-private` | 敏感数据（用户 ID、权限、小段状态） | 使用 `Key` 加密 + 校验，**既保密又防篡改** |

### 基本用法

关键规则：`jar.add(...)` / `jar.remove(...)` 会返回一个**新的 jar**（链式调用），你必须把它作为响应的一部分返回出去，修改才会变成 `Set-Cookie` 头；只用不还等于什么都没做（类型上带了 `#[must_use]`，忘返回编译器会警告）。

```rust
use axum::{
    response::Redirect,
    routing::{get, post},
    Router,
};
use axum_extra::extract::cookie::{Cookie, CookieJar, SameSite};

// 登录：写入会话 Cookie，并跳转
async fn login(jar: CookieJar) -> (CookieJar, Redirect) {
    let jar = jar.add(
        Cookie::build(("session_id", "abc123"))
            .http_only(true) // JS 读取不到，降低 XSS 窃取风险
            .secure(true)    // 只在 HTTPS 下发送
            .same_site(SameSite::Lax)
            .path("/")
            .build(),
    );

    // 必须把 jar 一起返回，Set-Cookie 才会出现在响应里
    (jar, Redirect::to("/me"))
}

// 读取 Cookie
async fn me(jar: CookieJar) -> String {
    match jar.get("session_id") {
        Some(cookie) => format!("已登录，session_id = {}", cookie.value()),
        None => "未登录".to_string(),
    }
}

// 退出登录：删除 Cookie
async fn logout(jar: CookieJar) -> (CookieJar, Redirect) {
    let jar = jar.remove(Cookie::from("session_id"));
    (jar, Redirect::to("/"))
}

let app = Router::new()
    .route("/login", post(login))
    .route("/me", get(me))
    .route("/logout", post(logout));
```

:::tip `cookie` crate 的重导出
`axum_extra::extract::cookie` 重导出了底层 `cookie` crate 的 `Cookie`、`SameSite`、`Expiration`、`Key` 等类型，一般不需要单独把 `cookie` 加进依赖；需要更细的 Cookie 构建选项时，再直接查阅 `cookie` crate 文档。
:::

### 签名与加密 Cookie

`SignedCookieJar` 和 `PrivateCookieJar` 需要一把 `Key`。axum-extra 的约定是：**把 `Key` 放在应用状态里，并为 `Key` 实现 `FromRef`**（`FromRef` 的机制见[共享状态](state.html)）。

```rust
use axum::{
    extract::FromRef,
    response::Redirect,
    routing::{get, post},
    Router,
};
use axum_extra::extract::cookie::{Cookie, Key, PrivateCookieJar};

#[derive(Clone)]
struct AppState {
    key: Key,
}

// 让 PrivateCookieJar 能从 AppState 里取出 Key
impl FromRef<AppState> for Key {
    fn from_ref(state: &AppState) -> Self {
        state.key.clone()
    }
}

async fn set_secret(jar: PrivateCookieJar) -> (PrivateCookieJar, Redirect) {
    let jar = jar.add(Cookie::new("secret", "only-server-can-read"));
    (jar, Redirect::to("/get"))
}

async fn get_secret(jar: PrivateCookieJar) -> String {
    match jar.get("secret") {
        Some(cookie) => format!("解密出的值：{}", cookie.value()),
        None => "没有这个 Cookie（或已被篡改）".to_string(),
    }
}

let state = AppState {
    // 生产环境不要每次启动都生成新 key，否则重启后所有旧 Cookie 全部失效
    key: Key::generate(),
};

let app = Router::new()
    .route("/set", post(set_secret))
    .route("/get", get(get_secret))
    .with_state(state);
```

要点：

- **`Key` 必须持久、保密**。生产环境通常从环境变量或密钥管理服务读取 64 字节密钥：`Key::from(&[u8; 64])`；只有 32 字节主密钥时，可以开启 `cookie-key-expansion` feature 用 `Key::derive_from(&[u8; 32])` 派生。
- 换 `Key` 等于让所有已签发的签名/加密 Cookie 失效（用户会被登出），这是预期行为。
- 用 `Arc<AppState>` 包装状态时无法直接 `impl FromRef<Arc<AppState>> for Key`，官方文档建议用 newtype（`struct AppState(Arc<InnerState>)` 并手动 `Deref`），或把 `Key` 字段放在外层结构体里。
- `SignedCookieJar` 的用法与 `PrivateCookieJar` 完全一样，只是类型名不同；记住它**不加密**，只是防篡改。

:::warn Cookie 与 CSRF
Cookie 会被浏览器自动附带在请求上，涉及状态变更的接口（POST/PUT/DELETE）要考虑 CSRF 防护，例如校验 `Origin` / `Sec-Fetch-Site` 头、使用 `SameSite=Lax/Strict`，或使用 CSRF token。
:::

## `Either`：把多个提取器 / 响应合成一个类型

开启 `either` 模块（无需 feature，默认可用）后，可以用 `Either`、`Either3` 到 `Either8` 表示「几种可能之一」。

作为**提取器**——按顺序尝试，第一个成功的生效；全部失败时返回**最后一个**提取器的拒绝：

```rust
use axum_extra::either::Either3;
use axum::Router;
use axum::routing::get;

// 假设 Admin 和 User 都实现了 FromRequestParts
async fn handler(role: Either3<Admin, User, Guest>) {
    match role {
        Either3::E1(admin) => { /* 管理员 */ }
        Either3::E2(user) => { /* 普通用户 */ }
        Either3::E3(guest) => { /* 访客 */ }
    }
}
```

作为**响应**——处理器在不同分支返回不同类型时，不想用 `Response` 擦除类型，可以用 `Either3`：

```rust
use axum::{
    http::StatusCode,
    response::IntoResponse,
    Json,
};
use axum_extra::either::Either3;
use serde_json::{json, Value};

async fn handler(found: bool) -> Either3<Json<Value>, &'static str, StatusCode> {
    if found {
        Either3::E1(Json(json!({ "data": "..." })))
    } else if some_condition() {
        Either3::E2("兜底文本")
    } else {
        Either3::E3(StatusCode::NOT_FOUND)
    }
}

fn some_condition() -> bool { false }
```

`Either` 只有两个分支（`E1` / `E2`），`Either3` 到 `Either8` 依次增加。

## `WithRejection`：自定义提取失败时的响应

内置提取器失败时返回自己的拒绝类型（如 `JsonRejection`），格式和你的 API 统一错误结构可能对不上。开启 `with-rejection` feature 后，`WithRejection` 可以包住任意提取器，并把它失败时的拒绝**转换成你指定的类型**：

```rust
use axum::{
    extract::rejection::JsonRejection,
    response::{IntoResponse, Response},
    routing::post,
    Json, Router,
};
use axum_extra::extract::WithRejection;
use serde::Deserialize;

#[derive(Deserialize)]
struct Payload {
    name: String,
}

// 自己的拒绝类型
struct ApiError(JsonRejection);

impl From<JsonRejection> for ApiError {
    fn from(rejection: JsonRejection) -> Self {
        ApiError(rejection)
    }
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        let status = self.0.status();
        let message = self.0.body_text();
        (status, Json(serde_json::json!({ "error": message }))).into_response()
    }
}

async fn handler(
    // Json 成功时得到 Payload；失败时错误会经由 ApiError 转成响应
    WithRejection(Json(payload), _): WithRejection<Json<Payload>, ApiError>,
) -> String {
    format!("hello {}", payload.name)
}

let app = Router::new().route("/users", post(handler));
```

约束是：`R`（自定义错误）需要实现 `IntoResponse`，并且 `From<E::Rejection>`。注意 `WithRejection` 只能包一个提取器，若处理器有多个提取器，每个都要单独包。

## `Cached`：同一次请求内缓存提取结果

如果多个提取器或处理器都要反复执行同一个「昂贵」的提取逻辑（比如查数据库拿当前登录用户、解析会话），开启 `cached` feature 后用 `Cached<T>` 只算一次，结果缓存在**当前请求的 extensions** 里：

```rust
use axum::{
    extract::FromRequestParts,
    http::request::Parts,
};
use axum_extra::extract::Cached;

// 假设 Session 的提取很昂贵（要查库或解 JWT）
#[derive(Clone)]
struct Session { /* ... */ }

impl<S> FromRequestParts<S> for Session where S: Send + Sync {
    type Rejection = (axum::http::StatusCode, String);

    async fn from_request_parts(_parts: &mut Parts, _state: &S) -> Result<Self, Self::Rejection> {
        // 这里做昂贵的加载……
        Ok(Session { /* ... */ })
    }
}

async fn handler1(Cached(session): Cached<Session>) {
    // 第一次调用：真正执行 Session::from_request_parts
    let _ = session;
}

async fn handler2(
    Cached(session_a): Cached<Session>, // 命中缓存
    Cached(session_b): Cached<Session>, // 同一个请求内也命中缓存
) {
    let _ = (session_a, session_b);
}
```

注意两点：

- 缓存是**按类型**区分的，同一类型只能缓存一个值；缓存只在当前请求内有效，不会跨请求复用。
- `Session` 需要是 `Clone`，因为会从缓存里克隆一份给调用方。

上面的 `handler1` / `handler2` 是示意写法；实际使用时通常是把 `Cached<Session>` 作为其他提取器的内部依赖，让同一个请求里多处获取 `Session` 时只查一次。

## `JsonLines`：NDJSON 流

换行分隔 JSON（每行一个 JSON 文档，也叫 NDJSON、JSON Lines）常见于日志导出、批量导入和大模型流式输出。开启 `json-lines` feature 后，同一个 `JsonLines<T>` 既可以当提取器（读请求流），也可以当响应（写响应流）。

作为**提取器**，逐条读取请求体里的 JSON：

```rust
use axum::routing::post;
use axum::Router;
use axum_extra::json_lines::JsonLines;
use futures_util::stream::StreamExt;

async fn ingest(mut stream: JsonLines<serde_json::Value>) {
    while let Some(value) = stream.next().await {
        match value {
            Ok(value) => println!("收到一条：{value}"),
            Err(err) => {
                eprintln!("解析失败：{err}");
                break;
            }
        }
    }
}

let app = Router::new().route("/ingest", post(ingest));
```

作为**响应**，把任意 `Stream<Item = Result<T, E>>` 序列化成 NDJSON 响应：

```rust
use axum::{response::Response, BoxError};
use axum_extra::json_lines::JsonLines;
use futures_core::stream::Stream;
use serde::Serialize;

#[derive(Serialize)]
struct Row {
    id: u32,
    name: String,
}

fn rows() -> impl Stream<Item = Result<Row, BoxError>> {
    // 实际中可能来自数据库游标或文件读取
    futures_util::stream::iter(vec![
        Ok(Row { id: 1, name: "a".into() }),
        Ok(Row { id: 2, name: "b".into() }),
    ])
}

async fn export() -> Response {
    JsonLines::new(rows()).into_response()
}
```

响应会自动设置 `content-type: application/x-ndjson`。

## 类型安全路由：`TypedPath` 与 `vpath!`

开启 `typed-routing` feature 后，可以把路径和处理器参数绑定成一个类型，省去手写路径字符串与 `Path<...>` 的重复，还能反向生成 URL。

```rust
use axum::Router;
use axum_extra::routing::{RouterExt, TypedPath};
use serde::Deserialize;

// 路径 /users/{id} 对应类型 UsersMember
#[derive(TypedPath, Deserialize)]
#[typed_path("/users/{id}")]
struct UsersMember {
    id: u32,
}

#[derive(TypedPath)]
#[typed_path("/users")]
struct UsersCollection;

// 处理器第一个参数必须是实现了 TypedPath 的类型
async fn users_show(UsersMember { id }: UsersMember) -> String {
    format!("用户 {id}")
}

async fn users_create(_: UsersCollection, body: String) -> String {
    format!("创建：{body}")
}

let app = Router::new()
    // 路径由处理器第一个参数的类型自动推导，不用再写路径字符串
    .typed_get(users_show)
    .typed_post(users_create);

// 也可以反向生成 URL（TypedPath 实现了 Display）
let member = UsersMember { id: 42 };
assert_eq!(member.to_string(), "/users/42");
```

要点：

- `#[derive(TypedPath)]` 会生成 `TypedPath` 实现、`FromRequest` 实现（用 `serde::Deserialize` 解析路径参数）以及 `Display` 实现（用于反向生成路径）。因此结构体必须派生 `Deserialize`，除非是单元结构体。
- `TypedPath` 必须是处理器函数的**第一个参数**，后面可以照常接其他提取器（如 `Json<T>`）。
- 路由方法来自 `RouterExt`：`typed_get`、`typed_post`、`typed_put`、`typed_delete`、`typed_patch`、`typed_head`、`typed_options`、`typed_trace` 等。
- `vpath!("/users/{id}")` 宏可以在**编译期**校验路径字面量是否合法（比如必须以 `/` 开头、路径参数必须写成 `{id}` 而不是 axum 0.7 的 `:id`），写错直接编译失败。

`axum_extra::routing::Resource` 则提供了 REST 风格的资源路由封装（`index` / `create` / `show` / `update` / `destroy` 对应不同方法），适合写 CRUD 时减少重复代码。

## 响应与中间件小工具

### `Attachment`：强制作为附件下载

开启 `attachment` feature 后，`Attachment<T>` 会设置 `Content-Disposition: attachment`，浏览器会弹出下载而不是直接展示：

```rust
use axum::{http::StatusCode, routing::get, Router};
use axum_extra::response::Attachment;

async fn download() -> Result<Attachment<String>, (StatusCode, String)> {
    let contents = tokio::fs::read_to_string("Cargo.toml")
        .await
        .map_err(|err| (StatusCode::NOT_FOUND, err.to_string()))?;

    Ok(Attachment::new(contents)
        .filename("Cargo.toml")
        .content_type("text/x-toml"))
}

let app = Router::new().route("/download", get(download));
```

### `FileStream`：流式文件响应

开启 `file-stream` feature 后，`FileStream<S>` 包装一个字节流响应，设置 `content-type`（根据文件名推导）和 `content-length`，并支持 HTTP Range 请求：

```rust
use axum::{http::StatusCode, routing::get, Router};
use axum_extra::response::FileStream;
use tokio::fs::File;
use tokio_util::io::ReaderStream;

async fn read_file() -> Result<FileStream<ReaderStream<File>>, (StatusCode, String)> {
    let file = File::open("video.mp4")
        .await
        .map_err(|err| (StatusCode::NOT_FOUND, err.to_string()))?;

    let reader = ReaderStream::new(file);

    Ok(FileStream::new(reader).file_name("video.mp4").content_size(1024))
}

let app = Router::new().route("/video", get(read_file));
```

`FileStream::into_range_response(start, end, total_size)` 可以手动构造 206 Partial Content 响应。如果只是做静态文件服务，用 `tower-http` 的 `ServeDir` / `ServeFile` 更省事。

### MIME 响应与错误响应

`axum_extra::response` 还重导出了一些小包装类型：

- `JavaScript<T>`、`Css<T>`、`Wasm<T>`：自动设置对应的 `content-type`（如 `application/javascript; charset=utf-8`）。
- `ErasedJson`（`erased-json` feature）：用于在处理器返回类型里**不暴露具体 JSON 类型**的场景，宏 `axum_extra::json!` 可以直接构造，适合返回类型要保密或经常变化时。
- `InternalServerError`（`error-response` feature）：把错误信息记录到日志，但对客户端只返回一个不泄露内部细节的 500 响应。

### `option_layer`：按条件挂载中间件

开启 `middleware` feature 后，`option_layer(Option<L>)` 把 `Option` 转成一个 `Layer`：`Some(layer)` 时挂载，`None` 时什么也不做。搭配 `tower-http` 使用非常方便：

```rust
use axum::{routing::get, Router};
use axum_extra::middleware::option_layer;
use std::time::Duration;
use tower_http::timeout::TimeoutLayer;

let timeout = Some(Duration::from_secs(10));

let app = Router::new()
    .route("/", get(|| async {}))
    .layer(option_layer(timeout.map(TimeoutLayer::new)));
```

### 其他模块一句话

- `axum_extra::extract::OptionalPath`（`optional-path`）：把 `/foo/{id?}` 这种可选路径参数解析成 `OptionalPath<T>`，参数缺失时得到 `None` 而不是 404。
- `axum_extra::protobuf::Protobuf<T>`（`protobuf`）：与 `Json<T>` 完全类似的用法，只是内容类型是 `application/x-protobuf`。
- `axum_extra::extract::JsonDeserializer`（`json-deserializer`）：不把整个请求体读进内存，而是把 JSON 的反序列化过程变成流式（适合超大数组）。
- `axum_extra::extract::Form` / `Query`：已标记弃用，请直接使用 axum 核心提供的同名类型。
- `axum_extra::extract::multipart::Multipart`：与核心版功能相同，但字段独占检查在运行时进行，`Field` 不借用 `Multipart`，可以 `'static`。和核心版的对比见 [Multipart](multipart.html) 一章。

## 一个组合示例：类型化路由 + 签名 Cookie

把几块拼起来看：注册 `/users/{id}` 的处理器，要求携带 `Authorization: Bearer` 头，并读取签名 Cookie 中的会话。

```rust
use axum::{http::StatusCode, Router};
use axum_extra::{
    TypedHeader,
    headers::Authorization,
    headers::authorization::Bearer,
    extract::cookie::SignedCookieJar,
    routing::TypedPath,
};
use serde::Deserialize;

#[derive(TypedPath, Deserialize)]
#[typed_path("/users/{id}")]
struct UserDetail {
    id: u32,
}

async fn show(
    UserDetail { id }: UserDetail,
    TypedHeader(auth): TypedHeader<Authorization<Bearer>>,
    jar: SignedCookieJar,
) -> Result<String, StatusCode> {
    let _ = auth.token();

    let session = jar.get("session_id").ok_or(StatusCode::UNAUTHORIZED)?;

    Ok(format!("用户 {id}，会话 {}", session.value()))
}

let app = Router::new().typed_get(show);
```

这个例子同时用到了 `TypedPath`、`TypedHeader` 和 `SignedCookieJar`，对应的 feature 是 `typed-routing`、`typed-header`、`cookie-signed`。

## 选型与使用建议

- **先用核心 axum**：`Json`、`Form`、`Query`、`Path` 这些核心都有，不必为了用「更全的版本」而引入 `axum-extra`。
- **常见第一批要开的 feature**：`typed-header`（写 API 几乎都会用到）、`cookie`（做登录会话）、`with-rejection`（统一错误格式）、`typed-routing`（喜欢类型安全路由时）。
- **注意版本匹配**：`axum-extra 0.12.x` 对应 axum 0.8.x；升级 axum 大版本时，`axum-extra` 需要同步升级。
- **不要为了省几行代码引入整个生态**：每个 feature 都只增加一点编译时间，但只开需要的，保持依赖干净。
