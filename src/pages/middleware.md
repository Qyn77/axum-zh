axum 在中间件方面很特别：它**没有自己专属的中间件系统**，而是直接集成 `tower`。这意味着 `tower` 和 `tower-http` 生态里的中间件都能直接在 axum 中使用。

不完整理解 tower 也能写 axum 中间件，但建议至少了解 tower 的基本概念（推荐读一读 tower 的官方指南，以及 `tower::ServiceBuilder` 的文档）。

## 中间件可以加在哪里

axum 允许你把中间件加到几乎所有层级：

- 整个路由器：`Router::layer` 和 `Router::route_layer`；
- 方法路由器：`MethodRouter::layer` 和 `MethodRouter::route_layer`；
- 单个处理器：`Handler::layer`。

:::note `layer` 与 `route_layer` 的区别
- `.layer(...)` 会包住路由器，包括**未匹配到路由的请求**（比如 404、405）。
- `.route_layer(...)` 只对**已经匹配到路由的请求**生效。常见用途是鉴权：未匹配的路径没必要先跑鉴权。
:::

## 一次应用多个中间件

推荐用 `tower::ServiceBuilder` 一次应用多个中间件，而不是反复调用 `.layer(...)`：

```rust
use axum::{
    routing::get,
    Extension,
    Router,
};
use tower_http::{trace::TraceLayer};
use tower::ServiceBuilder;

async fn handler() {}

#[derive(Clone)]
struct State {}

let app = Router::new()
    .route("/", get(handler))
    .layer(
        ServiceBuilder::new()
            .layer(TraceLayer::new_for_http())
            .layer(Extension(State {}))
    );
```

## 常用中间件

tower-http 里现成可用的中间件很多，例如：

- `TraceLayer`：高层 tracing / 日志；
- `CorsLayer`：处理 CORS；
- `CompressionLayer`：自动压缩响应；
- `RequestIdLayer` 与 `PropagateRequestIdLayer`：生成并透传请求 ID；
- `TimeoutLayer`：请求超时。

## 执行顺序

用 `Router::layer` 添加中间件时，**之前已经添加的路由**都会被这个中间件包起来。一般来说，这会导致中间件**从下往上**执行。

例如：

```rust
use axum::{routing::get, Router};

async fn handler() {}

let app = Router::new()
    .route("/", get(handler))
    .layer(layer_one)
    .layer(layer_two)
    .layer(layer_three);
```

可以把中间件想象成洋葱：每一层新加的中间件都包在之前所有层的外面：

```text
        请求
           |
           v
+----- layer_three -----+
| +---- layer_two ----+ |
| | +-- layer_one --+ | |
| | |               | | |
| | |    handler    | | |
| | |               | | |
| | +-- layer_one --+ | |
| +---- layer_two ----+ |
+----- layer_three -----+
           |
           v
        响应
```

具体流程是：

1. `layer_three` 最先收到请求；
2. 它做完自己的事，把请求交给 `layer_two`；
3. `layer_two` 交给 `layer_one`；
4. `layer_one` 交给 `handler`，处理器生成响应；
5. 响应回到 `layer_one`；
6. 再到 `layer_two`；
7. 最后经过 `layer_three` 返回给客户端。

实际情况会稍微复杂一点：任何中间件都可以**提前返回**，不再调用下一层（比如鉴权失败时），但“洋葱”是个很好用的心智模型。

### 用 ServiceBuilder 时顺序相反

前面推荐用 `ServiceBuilder` 一次加多个中间件，但这会影响顺序：

```rust
use tower::ServiceBuilder;
use axum::{routing::get, Router};

async fn handler() {}

let app = Router::new()
    .route("/", get(handler))
    .layer(
        ServiceBuilder::new()
            .layer(layer_one)
            .layer(layer_two)
            .layer(layer_three),
    );
```

`ServiceBuilder` 会把所有层组合成一个，并按**从上到下**的顺序执行：`layer_one` 最先收到请求，然后 `layer_two`、`layer_three`、`handler`；响应再依次经过 `layer_three`、`layer_two`、`layer_one` 返回。

从上到下的顺序通常更容易理解和记忆，这也是推荐 `ServiceBuilder` 的原因之一。

## 编写中间件

axum 提供多种写中间件的方式，抽象层级和优缺点各不相同，按需求选择。

### 方式一：`axum::middleware::from_fn`

适合以下情况：

- 你不熟悉手写 Future，更想用熟悉的 `async`/`await` 语法；
- 你不打算把中间件发布成 crate 供他人使用（这种写法只兼容 axum）。

`from_fn` 对函数有 5 条要求：

1. 必须是 `async fn`；
2. 可以有零个或多个 `FromRequestParts` 提取器参数；
3. 必须有且只有一个 `FromRequest` 提取器，且位于**倒数第二个**参数；
4. 最后一个参数必须是 `Next`；
5. 返回值必须实现 `IntoResponse`。

最简单的例子：

```rust
use axum::{
    Router,
    http,
    routing::get,
    response::Response,
    middleware::{self, Next},
    extract::Request,
};

async fn my_middleware(
    request: Request,
    next: Next,
) -> Response {
    // 在调用后续处理前对 `request` 做点什么……

    let response = next.run(request).await;

    // 调用之后对 `response` 做点什么……

    response
}

let app = Router::new()
    .route("/", get(|| async { /* ... */ }))
    .layer(middleware::from_fn(my_middleware));
```

在中间件里也可以运行提取器：

```rust
use axum::{
    Router,
    extract::Request,
    http::{StatusCode, HeaderMap},
    middleware::{self, Next},
    response::Response,
    routing::get,
};

async fn auth(
    // 运行 `HeaderMap` 提取器
    headers: HeaderMap,
    // 还可以加更多提取器，但最后一个提取器必须实现 `FromRequest`，
    // 而 `Request` 正好实现了它
    request: Request,
    next: Next,
) -> Result<Response, StatusCode> {
    match get_token(&headers) {
        Some(token) if token_is_valid(token) => {
            let response = next.run(request).await;
            Ok(response)
        }
        _ => {
            Err(StatusCode::UNAUTHORIZED)
        }
    }
}

fn get_token(headers: &HeaderMap) -> Option<&str> {
    // ...
    None
}

fn token_is_valid(token: &str) -> bool {
    // ...
    false
}

let app = Router::new()
    .route("/", get(|| async { /* ... */ }))
    .route_layer(middleware::from_fn(auth));
```

:::warn `from_fn` 不支持提取 `State`
`from_fn` 的函数参数里不能直接用 `State` 提取器。需要状态时请用 `from_fn_with_state`（见下文“中间件中访问状态”）。
:::

### 方式二：`axum::middleware::from_extractor`

适合以下情况：

- 你有一个类型，有时想把它当提取器用，有时想把它当中间件用。如果只需要当中间件，优先用 `from_fn`。

### 方式三：tower 的组合子

tower 提供了一些工具组合子，可以对请求或响应做简单修改，最常用的有：

- `ServiceBuilder::map_request`
- `ServiceBuilder::map_response`
- `ServiceBuilder::then`
- `ServiceBuilder::and_then`

适合以下情况：

- 只想做一个很小的、临时的操作，比如加一个响应头；
- 不打算把中间件发布成 crate 给别人用。

### 方式四：`tower::Service` + `Pin<Box<dyn Future>>`

想要最大控制力、又不想手写 Future 状态机时，可以实现 `tower::Service`，把 Future 装进 `BoxFuture`。适合以下情况：

- 中间件需要可配置（比如在 `Layer` 上提供 builder 方法，类似 `TraceLayer`）；
- 打算把中间件发布成 crate 给别人用；
- 你不熟悉手写 Future。

一个不错的模板：

```rust
use axum::{
    response::Response,
    body::Body,
    extract::Request,
};
use futures_core::future::BoxFuture;
use tower::{Service, Layer};
use std::task::{Context, Poll};

#[derive(Clone)]
struct MyLayer;

impl<S> Layer<S> for MyLayer {
    type Service = MyMiddleware<S>;

    fn layer(&self, inner: S) -> Self::Service {
        MyMiddleware { inner }
    }
}

#[derive(Clone)]
struct MyMiddleware<S> {
    inner: S,
}

impl<S> Service<Request> for MyMiddleware<S>
where
    S: Service<Request, Response = Response> + Send + 'static,
    S::Future: Send + 'static,
{
    type Response = S::Response;
    type Error = S::Error;
    // `BoxFuture` 是 `Pin<Box<dyn Future + Send + 'a>>` 的类型别名
    type Future = BoxFuture<'static, Result<Self::Response, Self::Error>>;

    fn poll_ready(&mut self, cx: &mut Context<'_>) -> Poll<Result<(), Self::Error>> {
        self.inner.poll_ready(cx)
    }

    fn call(&mut self, request: Request) -> Self::Future {
        let future = self.inner.call(request);
        Box::pin(async move {
            let response: Response = future.await?;
            Ok(response)
        })
    }
}
```

:::note 关于错误类型
把 `type Error` 定义为 `S::Error` 意味着你的中间件通常**不产生错误**。原则是：尽量返回一个响应，而不是用自定义错误类型中途退出。如果中间件内部调用的第三方库返回了特定错误类型，尽量把它转换成合理的响应，然后返回 `Ok(response)`。

如果你确实要自定义错误类型（比如 `type Error = BoxError` 或任何不是 `Infallible` 的类型），就必须配合 `HandleErrorLayer`，在那一层把错误转成响应：

```rust,ignore
ServiceBuilder::new()
    .layer(HandleErrorLayer::new(|_: BoxError| async {
        // axum 要求错误类型是 Infallible，
        // 所以自定义错误必须在这里处理掉
        StatusCode::BAD_REQUEST
    }))
    .layer(
        // <你真正会返回错误的那个 layer>
    );
```
:::

### 方式五：`tower::Service` + 手写 Future

如果你熟悉手写 Future（或者想学习），并且需要极致性能，可以不装箱 Future，直接实现 `tower::Service`。适合以下情况：

- 希望中间件开销尽可能低；
- 中间件需要可配置；
- 打算发布成 crate（比如贡献给 tower-http）；
- 熟悉手写 Future，或想学习异步 Rust 的底层原理。

学习路径推荐 tower 的指南 "Building a middleware from scratch"。

## 中间件的错误处理

axum 的错误处理模型要求处理器总是返回响应，但中间件是引入错误的常见来源。如果 hyper 收到错误，连接会被关闭且不发响应。因此 axum 要求这些错误被妥善处理：

```rust
use axum::{
    routing::get,
    error_handling::HandleErrorLayer,
    http::StatusCode,
    BoxError,
    Router,
};
use tower::{ServiceBuilder, timeout::TimeoutLayer};
use std::time::Duration;

async fn handler() {}

let app = Router::new()
    .route("/", get(handler))
    .layer(
        ServiceBuilder::new()
            // 这个中间件要放在 `TimeoutLayer` 上面，
            // 因为它负责接收 `TimeoutLayer` 返回的错误
            .layer(HandleErrorLayer::new(|_: BoxError| async {
                StatusCode::REQUEST_TIMEOUT
            }))
            .layer(TimeoutLayer::new(Duration::from_secs(10)))
    );
```

更详细的错误处理模型见[错误处理](error-handling.html)一章。

## 路由到服务与背压

一般来说，“在多个服务之间路由”和“背压（backpressure）”不太容易兼得。理想情况下，你应该在调用服务之前确认它已经准备好接收请求；但要知道该调用哪个服务，又必须先看到请求……这是一个鸡生蛋的问题。

常见做法有两种：

1. 只有所有目标服务都就绪时，才认为路由器本身就绪（例如 `tower::steer::Steer`）。
2. 始终认为所有服务都已就绪（`poll_ready` 总是返回 `Poll::Ready(Ok(()))`），然后在 `call` 返回的响应 Future 里真正等待就绪。

axum 采用第二种策略，因此它假设应用里所有服务都不关心背压。这带来两个结论：

- 不要在 axum 里路由到（或套用）**关心背压**的服务/中间件；至少应该加 `load_shed`，让请求快速被丢弃而不是越堆越多。
- 如果某个服务的 `poll_ready` 返回了错误，这个错误会在 `call` 返回的 Future 里出现，而**不是**在 `poll_ready` 里出现；底层服务也不会被丢弃，会继续用于后续请求。所以“`poll_ready` 失败就期待自己被丢弃”的服务不要用在 axum 里。

如果确实需要背压敏感的中间件，可以把它套在**整个应用**外面（因为 `Router` 本身就是 `Service`）：

```rust
use axum::{
    routing::get,
    Router,
};
use tower::ServiceBuilder;

async fn handler() { /* ... */ }

let app = Router::new().route("/", get(handler));

let app = ServiceBuilder::new()
    .layer(some_backpressure_sensitive_middleware)
    .service(app);
```

但这样套在整个应用外面时，要自己确保错误仍被正确处理。

另外，由 `async fn` 创建的处理器本身不关心背压、总是就绪——所以如果你没用任何 Tower 中间件，上面这些都不用操心。

## 在中间件中访问状态

怎么拿到状态取决于中间件怎么写。

### 在 `from_fn` 中间件中

用 `middleware::from_fn_with_state`：

```rust
use axum::{
    Router,
    http::StatusCode,
    routing::get,
    response::{IntoResponse, Response},
    middleware::{self, Next},
    extract::{Request, State},
};

#[derive(Clone)]
struct AppState { /* ... */ }

async fn my_middleware(
    State(state): State<AppState>,
    // 可以加更多提取器，但最后一个提取器必须实现 `FromRequest`，`Request` 正好是
    request: Request,
    next: Next,
) -> Response {
    // 使用 `state` 和 `request`……

    let response = next.run(request).await;

    // 处理 `response`……

    response
}

let state = AppState { /* ... */ };

let app = Router::new()
    .route("/", get(|| async { /* ... */ }))
    .route_layer(middleware::from_fn_with_state(state.clone(), my_middleware))
    .with_state(state);
```

### 在自定义 `tower::Layer` 中

```rust
use axum::{
    Router,
    routing::get,
    middleware::{self, Next},
    response::Response,
    extract::{State, Request},
};
use tower::{Layer, Service};
use std::task::{Context, Poll};

#[derive(Clone)]
struct AppState {}

#[derive(Clone)]
struct MyLayer {
    state: AppState,
}

impl<S> Layer<S> for MyLayer {
    type Service = MyService<S>;

    fn layer(&self, inner: S) -> Self::Service {
        MyService {
            inner,
            state: self.state.clone(),
        }
    }
}

#[derive(Clone)]
struct MyService<S> {
    inner: S,
    state: AppState,
}

impl<S, B> Service<Request<B>> for MyService<S>
where
    S: Service<Request<B>>,
{
    type Response = S::Response;
    type Error = S::Error;
    type Future = S::Future;

    fn poll_ready(&mut self, cx: &mut Context<'_>) -> Poll<Result<(), Self::Error>> {
        self.inner.poll_ready(cx)
    }

    fn call(&mut self, req: Request<B>) -> Self::Future {
        // 在这里使用 `self.state`。
        //
        // 想直接从 `Request` 里运行提取器，可参考 `axum::RequestExt`。

        self.inner.call(req)
    }
}

async fn handler(_: State<AppState>) {}

let state = AppState {};

let app = Router::new()
    .route("/", get(handler))
    .layer(MyLayer { state: state.clone() })
    .with_state(state);
```

## 从中间件向处理器传递状态

中间件和处理器之间可以用 **request extensions** 传递数据（比如鉴权中间件提取出的当前用户）：

```rust
use axum::{
    Router,
    http::StatusCode,
    routing::get,
    response::{IntoResponse, Response},
    middleware::{self, Next},
    extract::{Request, Extension},
};

#[derive(Clone)]
struct CurrentUser { /* ... */ }

async fn auth(mut req: Request, next: Next) -> Result<Response, StatusCode> {
    let auth_header = req.headers()
        .get(http::header::AUTHORIZATION)
        .and_then(|header| header.to_str().ok());

    let auth_header = if let Some(auth_header) = auth_header {
        auth_header
    } else {
        return Err(StatusCode::UNAUTHORIZED);
    };

    if let Some(current_user) = authorize_current_user(auth_header).await {
        // 把当前用户放进 request extension，处理器就能用 Extension 提取它
        req.extensions_mut().insert(current_user);
        Ok(next.run(req).await)
    } else {
        Err(StatusCode::UNAUTHORIZED)
    }
}

async fn authorize_current_user(auth_token: &str) -> Option<CurrentUser> {
    // ...
    unimplemented!()
}

async fn handler(
    // 提取中间件放进去的当前用户
    Extension(current_user): Extension<CurrentUser>,
) {
    // ...
}

let app = Router::new()
    .route("/", get(handler))
    .route_layer(middleware::from_fn(auth));
```

响应扩展（response extensions）也可以用，但注意：**request extensions 不会自动搬到 response extensions**，需要的扩展要自己手动搬。

:::note 捕获用户时更推荐 task-local 吗？
也可以，但它只能共享给 `IntoResponse` 实现，且依赖执行器支持 task-local。教程类的对比见[共享状态](state.html)。
:::

## 在中间件里重写请求 URI

用 `Router::layer` 添加的中间件**在路由之后运行**——也就是说，等中间件跑起来时，路由匹配已经做完了，所以它不能用来重写请求 URI 以影响路由结果。

解决办法是把这个中间件套在**整个 `Router` 外面**（因为 `Router` 实现了 `Service`）：

```rust
use tower::Layer;
use axum::{
    Router,
    ServiceExt, // 用于 `into_make_service`
    response::Response,
    middleware::Next,
    extract::Request,
};

fn rewrite_request_uri<B>(req: Request<B>) -> Request<B> {
    // ...
    req
}

// 这可以是任何 `tower::Layer`
let middleware = tower::util::MapRequestLayer::new(rewrite_request_uri);

let app = Router::new();

// 把 layer 套在整个 `Router` 外面
// 这样中间件会在 `Router` 收到请求之前运行
let app_with_middleware = middleware.layer(app);

let listener = tokio::net::TcpListener::bind("0.0.0.0:3000").await.unwrap();
axum::serve(listener, app_with_middleware.into_make_service()).await.unwrap();
```
