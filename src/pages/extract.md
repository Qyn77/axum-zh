提取器（extractor）负责把 HTTP 请求「拆」成处理器需要的各种数据。可以说，写 axum 应用一多半时间都在和提取器打交道。

## 提取器是什么

处理器函数是一个 `async` 函数，可以接受任意数量的「提取器」作为参数。提取器就是实现了 `FromRequest` 或 `FromRequestParts` 的类型。

例如 `Json` 就是一个提取器：它消耗请求体，并把 JSON 反序列化成目标类型：

```rust
use axum::{
    extract::Json,
    routing::post,
    handler::Handler,
    Router,
};
use serde::Deserialize;

#[derive(Deserialize)]
struct CreateUser {
    email: String,
    password: String,
}

async fn create_user(Json(payload): Json<CreateUser>) {
    // ...
}

let app = Router::new().route("/users", post(create_user));
```

:::note 两个 trait 的区别
- `FromRequestParts`：只读取请求的「非请求体」部分（方法、URI、请求头、扩展等）。可以多次、任意顺序提取。
- `FromRequest`：需要**消耗请求体**。整个请求只能有一个这样的提取器，而且必须是处理器的最后一个参数。
:::

## 常用提取器

```rust
use axum::{
    extract::{Request, Json, Path, Extension, Query},
    routing::post,
    http::header::HeaderMap,
    body::{Bytes, Body},
    Router,
};
use serde_json::Value;
use std::collections::HashMap;

// `Path` 给出路径参数并反序列化它们（详见其文档）
async fn path(Path(user_id): Path<u32>) {}

// `Query` 给出查询参数并反序列化它们
async fn query(Query(params): Query<HashMap<String, String>>) {}

// `HeaderMap` 给出所有请求头
async fn headers(headers: HeaderMap) {}

// `String` 消耗请求体，并保证它是合法的 UTF-8
async fn string(body: String) {}

// `Bytes` 给出原始请求体
async fn bytes(body: Bytes) {}

// 前面已经见过：把请求体解析为 JSON
async fn json(Json(payload): Json<Value>) {}

// `Request` 给出整个请求，控制力最强
async fn request(request: Request) {}

// `Extension` 从「请求扩展（request extensions）」中取数据
// 常用于在处理器之间共享状态
async fn extension(Extension(state): Extension<State>) {}

#[derive(Clone)]
struct State { /* ... */ }

let app = Router::new()
    .route("/path/{user_id}", post(path))
    .route("/query", post(query))
    .route("/string", post(string))
    .route("/bytes", post(bytes))
    .route("/json", post(json))
    .route("/request", post(request))
    .route("/extension", post(extension));
```

另外，`Form<T>`（默认开启的 `form` feature）用来解析 `application/x-www-form-urlencoded` 表单，用法与 `Query` 类似。

## 同时使用多个提取器

```rust
use axum::{
    extract::{Path, Query},
    routing::get,
    Router,
};
use uuid::Uuid;
use serde::Deserialize;

let app = Router::new().route("/users/{id}/things", get(get_user_things));

#[derive(Deserialize)]
struct Pagination {
    page: usize,
    per_page: usize,
}

async fn get_user_things(
    Path(user_id): Path<Uuid>,
    Query(pagination): Query<Pagination>,
) {
    // ...
}
```

## 提取器的顺序

提取器总是**从左到右**按函数参数顺序执行。

请求体是一条异步流，**只能被消费一次**。因此处理器里最多只能有一个消耗请求体的提取器；axum 通过要求这类提取器必须是**最后一个参数**来在编译期保证这一点。

```rust
use axum::{extract::State, http::{Method, HeaderMap}};

#[derive(Clone)]
struct AppState {}

async fn handler(
    // `Method` 和 `HeaderMap` 不消耗请求体，放在参数列表哪里都可以（但在 `body` 之前）
    method: Method,
    headers: HeaderMap,
    // `State` 也是提取器，同样必须在 `body` 之前
    State(state): State<AppState>,
    // `String` 消耗请求体，所以必须是最后一个提取器
    body: String,
) {
    // ...
}
```

如果 `String` 不是最后一个参数，会得到编译错误：

```rust title="编译失败示例"
use axum::http::Method;

async fn handler(
    // 这样不行：`String` 必须是最后一个参数
    body: String,
    method: Method,
) {
    // ...
}
```

同理，你也不能消费请求体两次：

```rust title="编译失败示例"
use axum::Json;
use serde::Deserialize;

#[derive(Deserialize)]
struct Payload {}

async fn handler(
    // `String` 和 `Json` 都会消耗请求体，不能同时使用
    string_body: String,
    json_body: Json<Payload>,
) {
    // ...
}
```

axum 强制这一点的具体规则是：**最后一个提取器必须实现 `FromRequest`，其余所有提取器必须实现 `FromRequestParts`**。

## 处理提取器拒绝（Rejection）

如果提取失败，默认会直接返回错误响应，处理器根本不会被调用。如果希望在某个处理器内部自行处理失败情况，可以把提取器包进 `Result`，错误类型就是该提取器的「拒绝类型」（rejection）：

```rust
use axum::{
    extract::{Json, rejection::JsonRejection},
    routing::post,
    Router,
};
use serde_json::Value;

async fn create_user(payload: Result<Json<Value>, JsonRejection>) {
    match payload {
        Ok(payload) => {
            // 拿到了合法的 JSON 负载
        }
        Err(JsonRejection::MissingJsonContentType(_)) => {
            // 请求没有 `Content-Type: application/json` 请求头
        }
        Err(JsonRejection::JsonDataError(_)) => {
            // 请求体无法反序列化为目标类型
        }
        Err(JsonRejection::JsonSyntaxError(_)) => {
            // 请求体存在语法错误
        }
        Err(JsonRejection::BytesRejection(_)) => {
            // 读取请求体失败
        }
        Err(_) => {
            // `JsonRejection` 标记了 `#[non_exhaustive]`，所以必须保留一个兜底分支
        }
    }
}

let app = Router::new().route("/users", post(create_user));
```

## 可选提取器

有些提取器除了实现 `FromRequestParts` / `FromRequest`，还实现了 `OptionalFromRequestParts` / `OptionalFromRequest`，因此可以放进 `Option` 里使用。

`Option` 的具体语义取决于该提取器对 `Optional*` 的实现。例如 `axum-extra` 的 `TypedHeader`：如果请求里没有你要提取的请求头，得到 `None`；但如果请求头**存在却解析失败**，请求仍然会被拒绝。

```rust
use axum::{routing::post, Router};
use axum_extra::{headers::UserAgent, TypedHeader};
use serde_json::Value;

async fn foo(user_agent: Option<TypedHeader<UserAgent>>) {
    if let Some(TypedHeader(user_agent)) = user_agent {
        // 客户端发送了 User-Agent
    } else {
        // 没有 User-Agent 请求头
    }
}

let app = Router::new().route("/foo", post(foo));
```

## 自定义提取器失败时的响应

提取器失败时会返回一个错误响应，并且不会调用你的处理器。想定制这个错误响应，有两种办法：

1. 像上一节那样使用 `Result<T, T::Rejection>`——适合只在单个处理器里用这个提取器的场景。
2. 自己写一个提取器，在 `FromRequest` 的实现里调用 axum 内置提取器，但为拒绝情况返回不同的响应（参考官方示例 `customize-extractor-error`）。

## 访问内部错误

axum 的内置提取器**不会直接暴露**内部错误类型。这样设计是为了保留灵活性：axum 可以在不破坏公开 API 的情况下更换内部实现。

例如 `Json` 内部用 `serde_json` 实现，但 `JsonRejection::JsonDataError` 并没有直接暴露 `serde_json::Error`。不过你仍然可以通过 `std::error::Error` 提供的方法（`source()` + `downcast_ref()`）把它找出来。核心写法大致如下：

```rust
use std::error::Error;

// 尝试把 `err` 向下转型为 `T`，失败就递归检查它的 source
fn find_error_source<'a, T>(err: &'a (dyn Error + 'static)) -> Option<&'a T>
where
    T: Error + 'static,
{
    if let Some(err) = err.downcast_ref::<T>() {
        Some(err)
    } else if let Some(source) = err.source() {
        find_error_source(source)
    } else {
        None
    }
}
```

:::warn 这不是稳定契约
`Json` 目前把 `serde_json::Error` 包在 `serde_path_to_error::Error` 里，所以可以用上面的方法取到行列号。但 axum 以后可能在不发布大版本的情况下更换内部错误类型，这种写法存在失效风险。
:::

## 定义自己的提取器

实现 `FromRequestParts` 或 `FromRequest` 即可。

### 实现 `FromRequestParts`

如果提取器**不需要访问请求体**，就实现 `FromRequestParts`：

```rust
use axum::{
    extract::FromRequestParts,
    routing::get,
    Router,
    http::{
        StatusCode,
        header::{HeaderValue, USER_AGENT},
        request::Parts,
    },
};

struct ExtractUserAgent(HeaderValue);

impl<S> FromRequestParts<S> for ExtractUserAgent
where
    S: Send + Sync,
{
    type Rejection = (StatusCode, &'static str);

    async fn from_request_parts(parts: &mut Parts, state: &S) -> Result<Self, Self::Rejection> {
        if let Some(user_agent) = parts.headers.get(USER_AGENT) {
            Ok(ExtractUserAgent(user_agent.clone()))
        } else {
            Err((StatusCode::BAD_REQUEST, "`User-Agent` header is missing"))
        }
    }
}

async fn handler(ExtractUserAgent(user_agent): ExtractUserAgent) {
    // ...
}

let app = Router::new().route("/foo", get(handler));
```

注意 `Rejection` 只需要实现 `IntoResponse`——这里直接用了 `(StatusCode, &'static str)` 元组。

### 实现 `FromRequest`

如果提取器**需要消费请求体**，就必须实现 `FromRequest`：

```rust
use axum::{
    extract::{Request, FromRequest},
    response::{Response, IntoResponse},
    body::{Bytes, Body},
    routing::get,
    Router,
    http::{
        StatusCode,
        header::{HeaderValue, USER_AGENT},
    },
};

struct ValidatedBody(Bytes);

impl<S> FromRequest<S> for ValidatedBody
where
    Bytes: FromRequest<S>,
    S: Send + Sync,
{
    type Rejection = Response;

    async fn from_request(req: Request, state: &S) -> Result<Self, Self::Rejection> {
        let body = Bytes::from_request(req, state)
            .await
            .map_err(IntoResponse::into_response)?;

        // 在这里做校验……

        Ok(Self(body))
    }
}

async fn handler(ValidatedBody(body): ValidatedBody) {
    // ...
}

let app = Router::new().route("/foo", get(handler));
```

### 不能同时直接实现两个 trait

除非你的提取器是在**包装另一个提取器**，否则不要对同一个类型同时直接实现 `FromRequest` 和 `FromRequestParts`——否则这个提取器会变得无法使用。这是 Rust 类型系统的一个限制：

```rust title="编译失败示例"
use axum::{
    Router,
    routing::get,
    extract::{FromRequest, Request, FromRequestParts},
    http::request::Parts,
    body::Body,
};
use std::convert::Infallible;

// 某个没有包装其他提取器的提取器
struct MyExtractor;

impl<S> FromRequest<S> for MyExtractor
where
    S: Send + Sync,
{
    type Rejection = Infallible;

    async fn from_request(req: Request, state: &S) -> Result<Self, Self::Rejection> {
        todo!()
    }
}

impl<S> FromRequestParts<S> for MyExtractor
where
    S: Send + Sync,
{
    type Rejection = Infallible;

    async fn from_request_parts(parts: &mut Parts, state: &S) -> Result<Self, Self::Rejection> {
        todo!()
    }
}

let app = Router::new().route(
    "/",
    // 真正把 `MyExtractor` 用进处理器时就会报错
    get(|_: MyExtractor| async {}),
);
```

解决办法：如果不需要包装其他提取器，只实现其中一个；如果要包装其他提取器，请看下面的「包装提取器」。

### 在自定义提取器里使用其他提取器

写自定义提取器时，经常需要复用已有提取器：

```rust
use axum::{
    extract::{Extension, FromRequestParts},
    http::{StatusCode, HeaderMap, request::Parts},
    response::{IntoResponse, Response},
    routing::get,
    Router,
};

#[derive(Clone)]
struct State {
    // ...
}

struct AuthenticatedUser {
    // ...
}

impl<S> FromRequestParts<S> for AuthenticatedUser
where
    S: Send + Sync,
{
    type Rejection = Response;

    async fn from_request_parts(parts: &mut Parts, state: &S) -> Result<Self, Self::Rejection> {
        // 可以直接调用其他提取器……
        let headers = HeaderMap::from_request_parts(parts, state)
            .await
            .map_err(|err| match err {})?;

        // ……或者用 `RequestExt` / `RequestPartsExt` 上的 `extract` / `extract_with_state`
        use axum::RequestPartsExt;
        let Extension(state) = parts.extract::<Extension<State>>()
            .await
            .map_err(|err| err.into_response())?;

        unimplemented!("这里真正去做鉴权")
    }
}

async fn handler(user: AuthenticatedUser) {
    // ...
}

let state = State { /* ... */ };

let app = Router::new().route("/", get(handler)).layer(Extension(state));
```

## 请求体大小限制

出于安全考虑，`Bytes` 默认**不接受超过 2MB 的请求体**。所有内部使用 `Bytes` 的提取器同样受限，包括 `String`、`Json` 和 `Form`。

需要调整或关闭限制时使用 `DefaultBodyLimit`：

```rust
use axum::{Router, routing::post, extract::DefaultBodyLimit};

let app = Router::new()
    .route("/upload", post(upload))
    // 把这条路由的请求体上限提高到 10MB
    .layer(DefaultBodyLimit::max(10 * 1024 * 1024));
```

如果想完全关闭限制，可以用 `DefaultBodyLimit::disable()`（请自行评估安全风险）。

## 包装其他提取器

如果你想写一个**泛型地包装另一个提取器**的提取器（被包装的提取器可能消耗请求体，也可能不消耗），就需要**同时实现 `FromRequest` 和 `FromRequestParts`**：

```rust
use axum::{
    Router,
    body::Body,
    routing::get,
    extract::{Request, FromRequest, FromRequestParts},
    http::{HeaderMap, request::Parts},
};
use std::time::{Instant, Duration};

// 一个包装其他提取器的提取器，顺便测量提取耗时
struct Timing<E> {
    extractor: E,
    duration: Duration,
}

impl<S, T> FromRequestParts<S> for Timing<T>
where
    S: Send + Sync,
    T: FromRequestParts<S>,
{
    type Rejection = T::Rejection;

    async fn from_request_parts(parts: &mut Parts, state: &S) -> Result<Self, Self::Rejection> {
        let start = Instant::now();
        let extractor = T::from_request_parts(parts, state).await?;
        let duration = start.elapsed();
        Ok(Timing {
            extractor,
            duration,
        })
    }
}

impl<S, T> FromRequest<S> for Timing<T>
where
    S: Send + Sync,
    T: FromRequest<S>,
{
    type Rejection = T::Rejection;

    async fn from_request(req: Request, state: &S) -> Result<Self, Self::Rejection> {
        let start = Instant::now();
        let extractor = T::from_request(req, state).await?;
        let duration = start.elapsed();
        Ok(Timing {
            extractor,
            duration,
        })
    }
}

async fn handler(
    // 这个用 `FromRequestParts` 实现
    _: Timing<HeaderMap>,
    // 这个用 `FromRequest` 实现
    _: Timing<String>,
) {}
```

## 记录拒绝日志

所有内置提取器都会记录拒绝日志，便于排查问题。查看日志需要开启 axum 的 `tracing` feature（默认开启），并打开 `axum::rejection=trace` 这个 tracing target，例如：

```bash
RUST_LOG=info,axum::rejection=trace cargo run
```
