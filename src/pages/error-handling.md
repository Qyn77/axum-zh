axum 的错误处理模型建立在类型系统之上：它要求应用里的服务**永远不产生“未被处理的错误”**。理解这一点，后面所有写法都会顺理成章。

## axum 的错误处理模型

axum 构建在 `tower::Service` 之上，而 `tower::Service` 通过关联类型 `Error` 来携带错误。如果某个 `Service` 产生了错误，并且这个错误一路冒泡到 hyper，那么连接会被**直接终止**，客户端收不到任何响应。

这通常不是我们想要的结果。所以 axum 借助类型系统保证：**你总会产出一个响应**。

做法是：axum 要求所有服务的错误类型都是 `Infallible`——一个“永远不会发生”的错误类型。也就是说，从类型层面就不允许有错误漏到 hyper。

这意味着，如果你写出这样的处理器：

```rust
use axum::http::StatusCode;

async fn handler() -> Result<String, StatusCode> {
    // ...
    todo!()
}
```

虽然看起来它可能用 `StatusCode` 失败，但这其实**不算“错误”**。当处理器返回 `Err(some_status_code)` 时，它依然会通过 `StatusCode` 的 `IntoResponse` 实现被转换成一个 `Response`，正常发送给客户端。

不管返回的是 `Err(StatusCode::NOT_FOUND)` 还是 `Err(StatusCode::INTERNAL_SERVER_ERROR)`，在 axum 眼里都不算错误——只是两种不同的响应而已。

:::tip 更实用的做法
比起直接用 `StatusCode`，更好的方式是使用一个**中间错误类型**，并让它实现 `IntoResponse`（或者通过 `?` 的 `From` 转换链最终能变成 `Response`）。这样处理器里就可以愉快地用 `?` 了：

```rust
use axum::{
    http::StatusCode,
    response::{IntoResponse, Response},
};

// 自定义错误类型
enum AppError {
    UserNotFound,
    DatabaseDown,
    // ...
}

impl IntoResponse for AppError {
    fn into_response(self) -> Response {
        let (status, message) = match self {
            AppError::UserNotFound => (StatusCode::NOT_FOUND, "user not found"),
            AppError::DatabaseDown => (StatusCode::INTERNAL_SERVER_ERROR, "database error"),
        };
        (status, message).into_response()
    }
}

async fn handler() -> Result<&'static str, AppError> {
    let user = load_user().await?; // `?` 把具体错误转换成 `AppError`
    Ok("ok")
}

async fn load_user() -> Result<(), AppError> {
    Ok(())
}
```

官方示例：[`anyhow-error-response`](https://github.com/tokio-rs/axum/blob/main/examples/anyhow-error-response/src/main.rs)（通用的 boxed 错误）、[`error-handling`](https://github.com/tokio-rs/axum/blob/main/examples/error-handling/src/main.rs)（应用定制的详细错误）。
:::

同样的规则也适用于**提取器**：如果提取器不匹配请求，请求会被拒绝并直接返回一个响应，你的处理器不会被调用。如何处理提取器失败，见[提取器：处理提取器拒绝](extract.html#sec-5)。

## 路由到可能失败的 Service

如果你只写 `async fn` 处理器，基本不用操心错误。但如果你嵌入了普通的 `Service`，或者应用了中间件——它们可能产生错误——你就必须告诉 axum 怎么把这些错误转换成响应。

用 `HandleError` 包装一个可能失败的服务：它把错误转成响应，并把服务的错误类型从具体错误（如 `anyhow::Error`）变成 `Infallible`。

```rust
use axum::{
    Router,
    body::Body,
    http::{Request, Response, StatusCode},
    error_handling::HandleError,
};

async fn thing_that_might_fail() -> Result<(), anyhow::Error> {
    Ok(())
    // ...
}

// 这个服务可能以 `anyhow::Error` 失败
let some_fallible_service = tower::service_fn(|_req| async {
    thing_that_might_fail().await?;
    Ok::<_, anyhow::Error>(Response::new(Body::empty()))
});

let app = Router::new().route_service(
    "/",
    // 不能直接把 `some_fallible_service` 路由上去，因为它可能失败。
    // 必须用 `HandleError`：它把错误转成响应，并把错误类型从
    // `anyhow::Error` 变成 `Infallible`。
    HandleError::new(some_fallible_service, handle_anyhow_error),
);

// 错误处理函数：把错误转换成实现了 `IntoResponse` 的东西
async fn handle_anyhow_error(err: anyhow::Error) -> (StatusCode, String) {
    (
        StatusCode::INTERNAL_SERVER_ERROR,
        format!("Something went wrong: {err}"),
    )
}
```

## 处理可能失败的中间件

同样的道理，中间件产生的错误也必须处理。这时使用 `HandleErrorLayer`：

```rust
use axum::{
    Router,
    BoxError,
    routing::get,
    http::StatusCode,
    error_handling::HandleErrorLayer,
};
use std::time::Duration;
use tower::ServiceBuilder;

let app = Router::new()
    .route("/", get(|| async {}))
    .layer(
        ServiceBuilder::new()
            // `timeout` 会在处理太慢时产生错误，所以必须处理这些错误
            .layer(HandleErrorLayer::new(handle_timeout_error))
            .timeout(Duration::from_secs(30))
    );

async fn handle_timeout_error(err: BoxError) -> (StatusCode, String) {
    if err.is::<tower::timeout::error::Elapsed>() {
        (
            StatusCode::REQUEST_TIMEOUT,
            "Request took too long".to_string(),
        )
    } else {
        (
            StatusCode::INTERNAL_SERVER_ERROR,
            format!("Unhandled internal error: {err}"),
        )
    }
}
```

:::warn 顺序很重要
`HandleErrorLayer` 必须放在**会产生错误的那个层的外面（上方）**，因为错误是从内层往外层传的。上面代码里先 `HandleErrorLayer` 后 `timeout`，因为 `ServiceBuilder` 是自上而下执行的：请求先进入 `HandleErrorLayer` 那一层，再进入 `timeout`，所以 `timeout` 抛出的错误会先被上方的 `HandleErrorLayer` 接住。
:::

## 在错误处理函数里使用提取器

`HandleErrorLayer` 还支持在错误处理函数里运行提取器：

```rust
use axum::{
    Router,
    BoxError,
    routing::get,
    http::{StatusCode, Method, Uri},
    error_handling::HandleErrorLayer,
};
use std::time::Duration;
use tower::ServiceBuilder;

let app = Router::new()
    .route("/", get(|| async {}))
    .layer(
        ServiceBuilder::new()
            // `timeout` 会在处理太慢时产生错误，所以必须处理这些错误
            .layer(HandleErrorLayer::new(handle_timeout_error))
            .timeout(Duration::from_secs(30))
    );

async fn handle_timeout_error(
    // `Method` 和 `Uri` 是提取器，所以可以放在这里
    method: Method,
    uri: Uri,
    // 最后一个参数必须是错误本身
    err: BoxError,
) -> (StatusCode, String) {
    (
        StatusCode::INTERNAL_SERVER_ERROR,
        format!("`{method} {uri}` failed with {err}"),
    )
}
```

规则和处理器一样：错误必须是**最后一个参数**，它前面的参数都是提取器。

## 小结

| 场景 | 是否可能产生“错误” | 处理方式 |
|---|---|---|
| `async fn` 处理器返回 `Result<T, E>` | 否 | `E` 实现 `IntoResponse`，错误会变成响应 |
| 提取器失败 | 否 | 提取器的 `Rejection` 实现 `IntoResponse`，直接返回响应 |
| 路由到普通 `Service` | 是 | `HandleError::new(service, handler)` |
| 中间件（如超时、限流） | 是 | `HandleErrorLayer::new(handler)`，放在对应层的外面 |

核心心法：**axum 里所有服务都必须以 `Infallible` 为错误类型**；一旦引入可能失败的东西，就用 `HandleError` / `HandleErrorLayer` 把它“接住”，转换成响应。
