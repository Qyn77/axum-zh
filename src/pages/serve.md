把路由器和处理器都写好之后，最后一步是**监听端口、运行应用**。axum 用 `axum::serve` 把这件事变得非常简单。

## 最小启动模板

```rust
use axum::{routing::get, Router};

#[tokio::main]
async fn main() {
    let app = Router::new().route("/", get(|| async { "Hello, World!" }));

    // 绑定地址并启动服务
    let listener = tokio::net::TcpListener::bind("0.0.0.0:3000").await.unwrap();
    axum::serve(listener, app).await.unwrap();
}
```

`axum::serve(listener, make_service)` 需要：

- 一个实现了 `axum::serve::Listener` 的监听器——最常用的是 `tokio::net::TcpListener`；
- 一个能接收连接并产生服务的 `make_service`——`Router<()>` 可以直接传进去。

`axum::serve` 同时支持 HTTP/1 和 HTTP/2。它的定位是「刻意保持简单、不提供配置」；如果你需要更细的配置（比如 bind 选项、连接自动配置等），直接用 `hyper` 或 `hyper-util`。

:::warn 必须是 `Router<()>`
还记得 `Router<S>` 的含义吗？`S` 表示**还缺**的状态类型。只有 `Router<()>`（不缺任何状态）才能交给 `serve`。用了 `State` 提取器后，记得调用 `.with_state(...)`。见[共享状态](state.html)。
:::

### 绑定地址怎么选

- `0.0.0.0:3000`：监听本机所有网卡，局域网内其他设备也能访问（**仅建议开发时这样用**）。
- `127.0.0.1:3000`：只监听本机回环地址，只有本机能访问。
- `0.0.0.0:0`：让操作系统分配一个空闲端口；之后可以用 `listener.local_addr()` 拿到实际端口（测试里很常用）。

## serve 可以运行什么

除了 `Router`，`MethodRouter` 和单个 `Handler` 也能直接传给 `serve`：

**运行一个 `MethodRouter`：**

```rust
use axum::routing::get;

let router = get(|| async { "Hello, World!" });

let listener = tokio::net::TcpListener::bind("0.0.0.0:3000").await.unwrap();
axum::serve(listener, router).await.unwrap();
```

**运行一个 `Handler`：**

```rust
use axum::handler::HandlerWithoutStateExt;

async fn handler() -> &'static str {
    "Hello, World!"
}

let listener = tokio::net::TcpListener::bind("0.0.0.0:3000").await.unwrap();
axum::serve(listener, handler.into_make_service()).await.unwrap();
```

## 优雅关闭（graceful shutdown）

直接 Ctrl+C 停止进程时，正在处理中的请求会被打断。`Serve` 提供了 `with_graceful_shutdown`：收到关闭信号后停止接收新连接，并**等待已开始的请求完成**。

```rust
use std::time::Duration;
use axum::{http::StatusCode, routing::get, Router};
use tokio::net::TcpListener;
use tokio::signal;
use tower_http::timeout::TimeoutLayer;

#[tokio::main]
async fn main() {
    let app = Router::new()
        .route("/slow", get(|| tokio::time::sleep(Duration::from_secs(5))))
        .layer(
            // 优雅关闭会等待进行中的请求完成，
            // 再加一个超时层，避免请求永远挂着导致关不掉服务
            TimeoutLayer::with_status_code(
                StatusCode::REQUEST_TIMEOUT,
                Duration::from_secs(10),
            ),
        );

    let listener = TcpListener::bind("0.0.0.0:3000").await.unwrap();

    axum::serve(listener, app)
        .with_graceful_shutdown(shutdown_signal())
        .await
        .unwrap();
}

/// 等到 Ctrl+C 或（Unix 上的）SIGTERM 后返回
async fn shutdown_signal() {
    let ctrl_c = async {
        signal::ctrl_c().await.expect("安装 Ctrl+C 处理器失败");
    };

    #[cfg(unix)]
    let terminate = async {
        signal::unix::signal(signal::unix::SignalKind::terminate())
            .expect("安装终止信号处理器失败")
            .recv()
            .await;
    };

    #[cfg(not(unix))]
    let terminate = std::future::pending::<()>();

    tokio::select! {
        _ = ctrl_c => {},
        _ = terminate => {},
    }
}
```

:::note 需要哪些 feature
- tokio 需要启用 `signal` feature（用 `full` 就已经包含）；
- `TimeoutLayer` 来自 `tower-http`，需要添加 `tower-http = { version = "0.6", features = ["timeout"] }`。
:::

## 获取连接信息：ConnectInfo

有时处理器需要知道客户端的地址（比如做限流、审计）。用 `ConnectInfo<T>` 提取器，并在启动时通过 `into_make_service_with_connect_info` 把连接信息传进去：

```rust
use std::net::SocketAddr;
use axum::{Router, routing::get, extract::ConnectInfo};

#[tokio::main]
async fn main() {
    let app = Router::new().route(
        "/",
        get(|ConnectInfo(addr): ConnectInfo<SocketAddr>| async move {
            format!("你的地址是 {addr}")
        }),
    );

    let listener = tokio::net::TcpListener::bind("0.0.0.0:3000").await.unwrap();

    axum::serve(
        listener,
        app.into_make_service_with_connect_info::<SocketAddr>(),
    )
    .await
    .unwrap();
}
```

如果处理器里写了 `ConnectInfo<SocketAddr>`，却直接传普通 `app` 给 `serve`，请求会因为提取失败而得到 500。这时要么改用 `into_make_service_with_connect_info`，要么在测试中用 `MockConnectInfo` 层（见[测试](testing.html)）。

## 关于 `serve` 的返回值

`axum::serve(...).await` 的 Future 虽然签名上返回 `io::Result<()>`，但它**正常运行时永远不会结束**；TCP socket 上的错误会在内部处理掉（当前实现是短暂休眠约 1 秒后继续），不会通过返回值抛出来。

所以你会看到两种常见写法：

- `.await.unwrap();` —— 用于 `main` 最后一行；
- `.await;` —— 直接忽略结果（因为编译器不会抱怨未处理的 `Result` 时更简洁）。

如果希望程序能优雅退出，需要配合 `with_graceful_shutdown(...)`，它会让 `serve` 在收到关闭信号并等完在途请求后结束。

## 相关链接

- [测试](testing.html)：不想启动真实服务器时怎么测。
- [中间件](middleware.html)：启动前给 `app` 加日志、超时等层。
- [错误处理](error-handling.html)：中间件和服务的错误怎么转成响应。
