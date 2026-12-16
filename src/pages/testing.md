测试 axum 应用比想象中简单：**`Router` 本身就实现了 `tower::Service`**，所以你可以直接把请求喂给它，不需要真的监听端口、启动 HTTP 服务器。

## 核心思路

- 把「构建应用」抽成一个函数（比如 `fn app() -> Router`），`main` 和测试都调用它；
- 在测试里用 `tower::ServiceExt::oneshot` 直接发请求；
- 读取响应的状态码和响应体做断言。

这样测试跑得快、不占端口，也不会出现端口冲突。

## 需要哪些开发依赖

```toml title="Cargo.toml"
[dev-dependencies]
tower = { version = "0.5", features = ["util"] }  # 提供 `oneshot`、`ready`、`call`
http-body-util = "0.1"                            # 用于读取响应体 `.collect()`
tokio = { version = "1", features = ["full"] }    # `#[tokio::test]`
serde_json = "1"
```

如果还要测试真实服务器，再加 `hyper-util`（见下文）。

## 把应用抽成函数

```rust title="src/main.rs"
use axum::{
    extract::ConnectInfo,
    routing::{get, post},
    Json, Router,
};
use tower_http::trace::TraceLayer;

/// 把构建应用的过程抽成函数，测试里可以直接调用，无需启动 HTTP 服务器
pub fn app() -> Router {
    Router::new()
        .route("/", get(|| async { "Hello, World!" }))
        .route(
            "/json",
            post(|payload: Json<serde_json::Value>| async move {
                Json(serde_json::json!({ "data": payload.0 }))
            }),
        )
        .route(
            "/whoami",
            get(|ConnectInfo(addr): ConnectInfo<std::net::SocketAddr>| async move {
                format!("Hi {addr}")
            }),
        )
        // 中间件也可以正常加
        .layer(TraceLayer::new_for_http())
}
```

:::tip 为什么不在测试里启动服务器
对于绝大多数场景，直接调用 `Router` 已经覆盖了路由、提取器、处理器、中间件和错误处理逻辑。只有当你确实想验证 TCP/HTTP 层面的行为时，才需要“真实服务器”测试。
:::

## 用 `oneshot` 发请求

```rust
#[cfg(test)]
mod tests {
    use super::*;
    use axum::{
        body::Body,
        http::{self, Request, StatusCode},
    };
    use http_body_util::BodyExt; // 用于 `.collect()`
    use serde_json::{json, Value};
    use tower::ServiceExt; // 提供 `oneshot`

    #[tokio::test]
    async fn hello_world() {
        let app = app();

        // `Router` 实现了 `tower::Service`，所以可以像普通服务一样调用，
        // 不需要启动 HTTP 服务器
        let response = app
            .oneshot(Request::get("/").body(Body::empty()).unwrap())
            .await
            .unwrap();

        assert_eq!(response.status(), StatusCode::OK);

        let body = response.into_body().collect().await.unwrap().to_bytes();
        assert_eq!(&body[..], b"Hello, World!");
    }
}
```

测试 JSON 接口：

```rust
    #[tokio::test]
    async fn json() {
        let app = app();

        let response = app
            .oneshot(
                Request::post("/json")
                    .header(http::header::CONTENT_TYPE, "application/json")
                    .body(Body::from(
                        serde_json::to_vec(&json!([1, 2, 3, 4])).unwrap(),
                    ))
                    .unwrap(),
            )
            .await
            .unwrap();

        assert_eq!(response.status(), StatusCode::OK);

        let body = response.into_body().collect().await.unwrap().to_bytes();
        let body: Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(body, json!({ "data": [1, 2, 3, 4] }));
    }
```

测试 404：

```rust
    #[tokio::test]
    async fn not_found() {
        let app = app();

        let response = app
            .oneshot(
                Request::get("/does-not-exist")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();

        assert_eq!(response.status(), StatusCode::NOT_FOUND);

        let body = response.into_body().collect().await.unwrap().to_bytes();
        assert!(body.is_empty());
    }
```

:::note `oneshot` 会消耗掉服务
`oneshot(self, req)` 按值接收服务，所以一次测试里想发多个请求时，要么每次重新调用 `app()`，要么使用下面的 `ready` + `call`。
:::

## 连续发多个请求：`ready` + `call`

```rust
    #[tokio::test]
    async fn multiple_requests() {
        // `into_service` 把 `Router` 变成可复用的 Service
        let mut app = app().into_service();

        let request = Request::get("/").body(Body::empty()).unwrap();
        let response = tower::ServiceExt::<Request<Body>>::ready(&mut app)
            .await
            .unwrap()
            .call(request)
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);

        // 同一个服务实例可以继续使用，不必 clone
        let request = Request::get("/").body(Body::empty()).unwrap();
        let response = tower::ServiceExt::<Request<Body>>::ready(&mut app)
            .await
            .unwrap()
            .call(request)
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
    }
```

## 测试依赖连接信息的处理器

像 `/whoami` 这种使用 `ConnectInfo<SocketAddr>` 的处理器，正常情况下由 `into_make_service_with_connect_info` 注入连接信息。测试里不方便这么搞，可以用 `MockConnectInfo` 层模拟：

```rust
    #[tokio::test]
    async fn with_connect_info() {
        use axum::extract::connect_info::MockConnectInfo;
        use std::net::SocketAddr;

        let app = app()
            .layer(MockConnectInfo(SocketAddr::from(([0, 0, 0, 0], 3000))));

        let response = app
            .oneshot(Request::get("/whoami").body(Body::empty()).unwrap())
            .await
            .unwrap();

        assert_eq!(response.status(), StatusCode::OK);
        let body = response.into_body().collect().await.unwrap().to_bytes();
        assert_eq!(&body[..], b"Hi 0.0.0.0:3000");
    }
```

## 启动真实服务器来测试（可选）

如果确实想走完整的 TCP + HTTP 流程，可以在测试里 `tokio::spawn` 一个 `axum::serve`，再用 HTTP 客户端去请求：

```rust
    #[tokio::test]
    async fn the_real_deal() {
        use tokio::net::TcpListener;

        // 绑定端口 0，让系统分配一个空闲端口
        let listener = TcpListener::bind("0.0.0.0:0").await.unwrap();
        let addr = listener.local_addr().unwrap();

        tokio::spawn(async move {
            axum::serve(listener, app()).await.unwrap();
        });

        let client = hyper_util::client::legacy::Client::builder(
            hyper_util::rt::TokioExecutor::new(),
        )
        .build_http();

        let response = client
            .request(
                Request::get(format!("http://{addr}"))
                    .header("Host", "localhost")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();

        let body = response.into_body().collect().await.unwrap().to_bytes();
        assert_eq!(&body[..], b"Hello, World!");
    }
```

对应的依赖：

```toml title="Cargo.toml"
[dev-dependencies]
hyper-util = { version = "0.1", features = ["client-legacy", "tokio"] }
```

## 容易混淆的两个 `ServiceExt`

| Trait | 来源 | 常用方法 |
|---|---|---|
| `tower::ServiceExt` | tower | `oneshot`、`ready`、`call`（用于测试、调用服务） |
| `axum::ServiceExt` | axum | `into_make_service`、`into_make_service_with_connect_info`（用于启动服务） |

测试里用的是 **tower 的** `ServiceExt`。如果两个都 `use` 进来出现方法冲突，就写全路径，例如 `tower::ServiceExt::<Request<Body>>::ready(&mut app)`。
