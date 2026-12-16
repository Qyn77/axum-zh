在 axum 里生成响应非常直接：**任何实现了 `IntoResponse` 的类型都能从处理器返回**。

## 构建响应

axum 为常见类型都提供了 `IntoResponse` 实现：

```rust
use axum::{
    Json,
    response::{Html, IntoResponse},
    http::{StatusCode, Uri, header::{self, HeaderMap, HeaderName}},
};

// `()` 得到一个空响应
async fn empty() {}

// String 的 content-type 是 `text/plain; charset=utf-8`
async fn plain_text(uri: Uri) -> String {
    format!("Hi from {}", uri.path())
}

// Bytes 的 content-type 是 `application/octet-stream`
async fn bytes() -> Vec<u8> {
    vec![1, 2, 3, 4]
}

// `Json` 的 content-type 是 `application/json`，适用于任何实现了 `serde::Serialize` 的类型
async fn json() -> Json<Vec<String>> {
    Json(vec!["foo".to_owned(), "bar".to_owned()])
}

// `Html` 的 content-type 是 `text/html`
async fn html() -> Html<&'static str> {
    Html("<p>Hello, World!</p>")
}

// `StatusCode` 得到一个带该状态码的空响应
async fn status() -> StatusCode {
    StatusCode::NOT_FOUND
}

// `HeaderMap` 得到一个带若干响应头的空响应
async fn headers() -> HeaderMap {
    let mut headers = HeaderMap::new();
    headers.insert(header::SERVER, "axum".parse().unwrap());
    headers
}

// 元组数组也可以表示响应头
async fn array_headers() -> [(HeaderName, &'static str); 2] {
    [
        (header::SERVER, "axum"),
        (header::CONTENT_TYPE, "text/plain")
    ]
}

// 用 `impl IntoResponse` 可以避免写出完整类型
async fn impl_trait() -> impl IntoResponse {
    [
        (header::SERVER, "axum"),
        (header::CONTENT_TYPE, "text/plain")
    ]
}
```

## 用元组组合响应

把各个部分放进元组，就能拼出更复杂的响应：

```rust
use axum::{
    Json,
    response::IntoResponse,
    http::{StatusCode, HeaderMap, Uri, header},
    extract::Extension,
};

// `(StatusCode, impl IntoResponse)` 会覆盖响应的状态码
async fn with_status(uri: Uri) -> (StatusCode, String) {
    (StatusCode::NOT_FOUND, format!("Not Found: {}", uri.path()))
}

// 用 `impl IntoResponse` 可以省去写完整类型
async fn impl_trait(uri: Uri) -> impl IntoResponse {
    (StatusCode::NOT_FOUND, format!("Not Found: {}", uri.path()))
}

// `(HeaderMap, impl IntoResponse)` 追加响应头
async fn with_headers() -> impl IntoResponse {
    let mut headers = HeaderMap::new();
    headers.insert(header::CONTENT_TYPE, "text/plain".parse().unwrap());
    (headers, "foo")
}

// 或者用元组数组更方便地构造响应头
async fn with_array_headers() -> impl IntoResponse {
    ([(header::CONTENT_TYPE, "text/plain")], "foo")
}

// 自定义响应头可以直接用字符串做 key
async fn with_array_headers_custom() -> impl IntoResponse {
    ([("x-custom", "custom")], "foo")
}

// `(StatusCode, headers, impl IntoResponse)` 同时设置状态码和响应头
// `headers` 可以是 `HeaderMap`，也可以是元组数组
async fn with_status_and_array_headers() -> impl IntoResponse {
    (
        StatusCode::NOT_FOUND,
        [(header::CONTENT_TYPE, "text/plain")],
        "foo",
    )
}

// `(Extension<_>, impl IntoResponse)` 设置响应扩展（response extensions）
async fn with_status_extensions() -> impl IntoResponse {
    (
        Extension(Foo("foo")),
        "foo",
    )
}

#[derive(Clone)]
struct Foo(&'static str);

// 或者把所有东西混着用
async fn all_the_things(uri: Uri) -> impl IntoResponse {
    let mut header_map = HeaderMap::new();
    if uri.path() == "/" {
        header_map.insert(header::SERVER, "axum".parse().unwrap());
    }

    (
        // 设置状态码
        StatusCode::NOT_FOUND,
        // 用数组设置响应头
        [("x-custom", "custom")],
        // 一些扩展
        Extension(Foo("foo")),
        Extension(Foo("bar")),
        // 动态构造的更多响应头
        header_map,
        // 最后是响应体
        "foo",
    )
}
```

一般来说，你可以返回下面这些元组形式：

- `(StatusCode, impl IntoResponse)`
- `(Parts, impl IntoResponse)`（`Parts` 指 `http::response::Parts`）
- `(Response<()>, impl IntoResponse)`
- `(T1, .., Tn, impl IntoResponse)`，其中 `T1` 到 `Tn` 都实现了 `IntoResponseParts`
- `(StatusCode, T1, .., Tn, impl IntoResponse)`，其中 `T1` 到 `Tn` 都实现了 `IntoResponseParts`
- `(Parts, T1, .., Tn, impl IntoResponse)`，其中 `T1` 到 `Tn` 都实现了 `IntoResponseParts`
- `(Response<()>, T1, .., Tn, impl IntoResponse)`，其中 `T1` 到 `Tn` 都实现了 `IntoResponseParts`

因为这些“部件”类型只能设置响应头和扩展，你**不会**不小心把状态码或响应体覆盖掉。

:::note 常见的 IntoResponseParts
`HeaderMap`、`[(HeaderName, &str); N]`、`[(String, String); N]`、`Extension<T>`、`AppendHeaders` 等都实现了它。
:::

## 需要更底层控制时

需要精细控制一切时，可以直接构造 `Response`：

```rust
use axum::{
    Json,
    response::{IntoResponse, Response},
    body::Body,
    http::StatusCode,
};

async fn response() -> Response {
    Response::builder()
        .status(StatusCode::NOT_FOUND)
        .header("x-foo", "custom header")
        .body(Body::from("not found"))
        .unwrap()
}
```

## 返回不同的响应类型

如果处理器需要返回多种响应类型，而 `Result<T, E>` 又不太合适，可以对每个分支调用 `.into_response()`，统一转成 `axum::response::Response`：

```rust
use axum::{
    response::{IntoResponse, Redirect, Response},
    http::StatusCode,
};

async fn handle() -> Response {
    if something() {
        "All good!".into_response()
    } else if something_else() {
        (
            StatusCode::INTERNAL_SERVER_ERROR,
            "Something went wrong...",
        ).into_response()
    } else {
        Redirect::to("/").into_response()
    }
}

fn something() -> bool {
    // ...
    true
}

fn something_else() -> bool {
    // ...
    true
}
```

常见的响应类型还有：

- `Html<T>`：HTML 响应；
- `Redirect`：重定向，例如 `Redirect::to("/")`；
- `NoContent`：`204 No Content`；
- `AppendHeaders`：追加响应头；
- `Sse<S>`：Server-Sent Events（需要 `tokio` feature）。

## 关于 `impl IntoResponse`

可以用 `impl IntoResponse` 作为处理器返回类型，避免手写很长的类型。比如：

```rust
use axum::http::StatusCode;

async fn handler() -> (StatusCode, [(&'static str, &'static str); 1], &'static str) {
    (StatusCode::OK, [("x-foo", "bar")], "Hello, World!")
}
```

用 `impl IntoResponse` 会更好写：

```rust
use axum::{http::StatusCode, response::IntoResponse};

async fn impl_into_response() -> impl IntoResponse {
    (StatusCode::OK, [("x-foo", "bar")], "Hello, World!")
}
```

但它有几个限制。

### 限制一：只能返回单一类型

```rust title="编译失败示例"
use axum::{http::StatusCode, response::IntoResponse};

async fn handler() -> impl IntoResponse {
    if check_something() {
        StatusCode::NOT_FOUND
    } else {
        "Hello, World!"
    }
}

fn check_something() -> bool {
    false
}
```

这个函数有时返回 `StatusCode`，有时返回 `&'static str`，而 `impl Trait` 要求只能有一个具体类型，所以编译不过。

### 限制二：和 `Result`、`?` 一起用时会导致类型推断失败

```rust title="编译失败示例"
use axum::{http::StatusCode, response::IntoResponse};

async fn handler() -> impl IntoResponse {
    create_thing()?;
    Ok(StatusCode::CREATED)
}

fn create_thing() -> Result<(), StatusCode> {
    Ok(())
}
```

原因是 `?` 可以借助 `From` trait 把错误转换成别的错误类型，但它不知道该转成哪种类型——返回类型只写了 `impl IntoResponse`。

写成 `Result<impl IntoResponse, impl IntoResponse>` 也经常不行：

```rust title="编译失败示例"
use axum::{http::StatusCode, response::IntoResponse};

async fn handler() -> Result<impl IntoResponse, impl IntoResponse> {
    create_thing()?;
    Ok(StatusCode::CREATED)
}

fn create_thing() -> Result<(), StatusCode> {
    Ok(())
}
```

解决办法是给错误指定一个**具体类型**，比如：

```rust
use axum::{http::StatusCode, response::IntoResponse};

async fn handler() -> Result<impl IntoResponse, StatusCode> {
    create_thing()?;
    Ok(StatusCode::CREATED)
}

fn create_thing() -> Result<(), StatusCode> {
    Ok(())
}
```

:::tip 实践建议
因为上面这些限制，官方建议：**除非你已经熟悉 `impl Trait` 的细节，否则尽量不要用 `impl IntoResponse`**。需要返回多种类型时，直接用 `.into_response()` 统一成 `Response`，或者定义具体的错误类型配合 `Result<T, E>`。
:::
