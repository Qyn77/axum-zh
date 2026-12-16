WebSocket 让浏览器和服务器之间建立一条**全双工**的长连接：握手完成后，双方都可以随时主动发消息。axum 在 `axum::extract::ws` 模块里提供了完整的服务端支持，底层基于 `tokio-tungstenite`。

这一章讲清楚四件事：怎么把连接升级成 WebSocket、怎么在连接里收发消息、怎么并发地读和写，以及消息类型、关闭码、子协议这些细节。

## 启用 WebSocket 支持

WebSocket 功能默认关闭，需要打开 `ws` feature：

```toml title="Cargo.toml"
[dependencies]
axum = { version = "0.8", features = ["ws"] }
tokio = { version = "1", features = ["full"] }
futures-util = "0.3"   # 需要 split 或 StreamExt / SinkExt 时使用
```

:::note 和其他章节一样
本站基于 axum 0.8.9。`extract::ws` 模块只有在启用 `ws` feature 后才会出现；FAQ 里常见的 `axum::extract::ws::WebSocketUpgrade` 找不到，多半就是忘了开这个 feature。
:::

## 最小可用示例

一个最简单的回声（echo）服务：

```rust title="src/main.rs"
use axum::{
    extract::ws::{Message, WebSocket, WebSocketUpgrade},
    response::Response,
    routing::any,
    Router,
};

#[tokio::main]
async fn main() {
    let app = Router::new().route("/ws", any(handler));

    let listener = tokio::net::TcpListener::bind("127.0.0.1:3000")
        .await
        .unwrap();
    axum::serve(listener, app).await.unwrap();
}

// 处理握手请求：返回 on_upgrade 构造出的响应
async fn handler(ws: WebSocketUpgrade) -> Response {
    ws.on_upgrade(handle_socket)
}

// 握手成功后，这个函数在单独的任务里运行，直到连接关闭
async fn handle_socket(mut socket: WebSocket) {
    while let Some(msg) = socket.recv().await {
        let msg = match msg {
            Ok(msg) => msg,
            // 连接出错（客户端异常断开等）
            Err(_) => return,
        };

        // 原样发回去；发送失败说明客户端已经断开
        if socket.send(msg).await.is_err() {
            return;
        }
    }
}
```

几个容易忽略的细节：

- **路由用 `any` 而不是 `get`**。HTTP/1.1 的 WebSocket 升级请求方法是 `GET`；而在 HTTP/2 及更高版本中，RFC 9113 规定用 `CONNECT`。用 `any(...)` 才能同时兼容两种版本。
- `WebSocketUpgrade` 是一个**提取器**，它检查 `Connection: Upgrade`、`Upgrade: websocket`、`Sec-WebSocket-Version`、`Sec-WebSocket-Key` 等请求头，任何一项不合法都会直接返回对应的拒绝响应（4xx）。
- `ws.on_upgrade(callback)` 会返回一个 `Response`（HTTP/1.1 下是 `101 Switching Protocols`，HTTP/2+ 下是 `200`），**必须把它作为处理器的返回值返回**，升级才会真正发生。它标了 `#[must_use]`，忘 return 时编译器会提醒你。
- 回调 `callback` 接收一个 `WebSocket`，在升级完成后由 axum 在后台任务中执行。回调返回时，连接随之关闭。

## 升级流程：什么时候还能拿到请求信息

整个生命周期可以分成两段：

```text
HTTP 请求
   │
   ▼
处理器运行（此时还能用普通提取器：State、HeaderMap、Query、ConnectInfo…）
   │  返回 ws.on_upgrade(回调)
   ▼
返回 101 Switching Protocols ──▶ 协议升级（后台任务）
                                     │
                                     ▼
                              回调(WebSocket) 开始运行
                              只能通过 socket.recv() / send() 通信
```

这带来一个很实际的影响：**升级完成之后，就拿不到 HTTP 请求头、`ConnectInfo` 这些东西了**。所以需要在升级前把想要的信息提取出来，然后 `move` 进回调闭包。

```rust
use axum::{
    extract::{ws::{Message, WebSocket, WebSocketUpgrade}, ConnectInfo, State},
    response::Response,
    routing::any,
    Router,
};
use std::net::SocketAddr;

#[derive(Clone)]
struct AppState {
    // ... 比如数据库连接池、广播通道
}

async fn handler(
    ws: WebSocketUpgrade,
    State(state): State<AppState>,
    ConnectInfo(addr): ConnectInfo<SocketAddr>,
) -> Response {
    // 升级前把状态和客户端地址捕获进闭包
    ws.on_upgrade(move |socket| handle_socket(socket, state, addr))
}

async fn handle_socket(mut socket: WebSocket, state: AppState, addr: SocketAddr) {
    // ...
}

let app = Router::new()
    .route("/ws", any(handler))
    .with_state(AppState { /* ... */ });
```

:::warn 提取器的顺序限制
`WebSocketUpgrade` 实现了 `FromRequestParts`，只要放在参数**不是最后一个**也能正常工作（它不消耗请求体），所以可以和其他提取器自由组合。真正要求「必须是最后一个」的是 `Multipart`、`Json` 这类消耗请求体的提取器，详见[提取器](extract.html)。
:::

## 并发收发：两种写法

`WebSocket` 同时实现了 `Stream<Item = Result<Message, Error>>` 和 `Sink<Message>`，所以既能 `recv()` 也能 `send()`。但一个任务里顺序地 `recv().await` 再 `send().await` 在等待期间会阻塞另一端——想要**同时**读和写，有两种常见方案。

### 方案一：actor 模式（推荐）

让**一个任务独占 `WebSocket`**，用 `tokio::select!` 在「从 socket 读消息」和「从 `mpsc` 通道收其他任务要发送的消息」之间竞争。其他任务想给客户端发消息，只需往通道里发。

这样做的好处是不需要给 socket 加锁，也就不会有锁竞争；而且 `WebSocket::recv` 是**取消安全（cancel safe）**的，直接放在 `select!` 分支里不会丢消息。

```rust
use axum::extract::ws::{Message, WebSocket};
use tokio::sync::mpsc;

async fn handle_socket(mut socket: WebSocket) {
    // 其他任务通过 tx 往客户端发消息
    let (tx, mut rx) = mpsc::channel::<Message>(32);
    tokio::spawn(background_task(tx));

    loop {
        tokio::select! {
            // 分支一：读取客户端发来的消息
            msg = socket.recv() => {
                match msg {
                    Some(Ok(msg)) => {
                        // 处理客户端消息，例如回声
                        if socket.send(msg).await.is_err() {
                            return;
                        }
                    }
                    // 客户端断开，或发生协议错误
                    _ => return,
                }
            }
            // 分支二：把其他任务要发的消息写给客户端
            Some(msg) = rx.recv() => {
                if socket.send(msg).await.is_err() {
                    // 客户端已断开
                    return;
                }
            }
        }
    }
}

async fn background_task(tx: mpsc::Sender<Message>) {
    // 例如定时推送、订阅消息队列……
    let _ = tx.send(Message::text("hello from background")).await;
}
```

:::tip 为什么 `recv` 取消安全很重要
`select!` 每一轮都会把没完成的分支「取消」掉。如果 `recv()` 被取消时会丢掉已读到一半的消息，那么高频推送的场景下就会莫名丢消息。axum 文档明确保证 `WebSocket::recv` 是取消安全的，可以放心放进 `select!`。
:::

### 方案二：`split()` 拆成读写两半

如果你更习惯「一个任务读、一个任务写」，可以用 `futures_util::StreamExt::split`：

```rust
use axum::extract::ws::{Message, WebSocket};
use futures_util::{
    sink::SinkExt,
    stream::{SplitSink, SplitStream, StreamExt},
};

async fn handle_socket(socket: WebSocket) {
    let (mut sender, mut receiver) = socket.split();

    tokio::spawn(write(sender));
    tokio::spawn(read(receiver));
}

async fn read(mut receiver: SplitStream<WebSocket>) {
    while let Some(Ok(msg)) = receiver.next().await {
        // 处理客户端消息
        println!("收到：{msg:?}");
    }
}

async fn write(mut sender: SplitSink<WebSocket, Message>) {
    // 主动向客户端推送
    let _ = sender.send(Message::text("hello")).await;
}
```

代价是：`split` 后的两半各自带一把锁，**每次读写都要加锁**。高并发或高频消息时性能不如 actor 模式，axum 文档也建议「优先用 actor 模式」。另外，两个任务需要互相感知退出时，可以参考下面的聊天室示例用 `select!` 互相 `abort`。

## `Message`：WebSocket 的消息类型

```rust
pub enum Message {
    Text(Utf8Bytes),          // 文本消息（保证是合法 UTF-8）
    Binary(Bytes),            // 二进制消息
    Ping(Bytes),              // Ping 帧，负载不超过 125 字节
    Pong(Bytes),              // Pong 帧，负载不超过 125 字节
    Close(Option<CloseFrame>),// 关闭帧，可带关闭码和原因
}
```

常用构造与读取方法：

| 方法 | 作用 |
|---|---|
| `Message::text(impl Into<Utf8Bytes>)` | 构造文本消息，例如 `Message::text("hi")` 或 `Message::text(String::from("hi"))` |
| `Message::binary(impl Into<Bytes>)` | 构造二进制消息，例如 `Message::binary(vec![1, 2, 3])` |
| `msg.to_text()` | 尝试以 `&str` 读取负载，二进制数据会做 UTF-8 校验 |
| `msg.into_text()` | 消耗消息，返回 `Result<Utf8Bytes, Error>` |
| `msg.into_data()` | 消费消息，取出原始字节 `Bytes`（文本按 UTF-8 字节返回） |
| `String` → `Message` | 通过 `From<String>` 可以直接 `.into()` 成文本消息 |

注意 `Message::Text` 里装的是 `Utf8Bytes`（一个保证合法的 UTF-8 字节串），而不是 `String`。这样做是为了避免从网络读入的消息产生非法 UTF-8；`Utf8Bytes` 提供 `from_static`、`as_str()`，也能直接 `as_str()` 判空、比较。写代码时 `Message::text("hello")` 最省事。

### Ping 和 Pong 会被自动处理

收到客户端的 `Ping` 时，**axum（底层 tungstenite）会自动回复一个 `Pong`**，你不需要手动处理；收到 `Ping` 消息你可以选择看一眼负载，也可以直接忽略。反过来，你想主动发 `Ping` 探活也可以，但要自己构造：

```rust
use axum::extract::ws::{Message, WebSocket};

async fn ping(socket: &mut WebSocket) {
    // 负载长度必须小于 125 字节；发送后对端会自动回 Pong
    let _ = socket.send(Message::Ping(vec![1, 2, 3].into())).await;
}
```

### 优雅关闭与关闭码

关闭连接有两种方式：

- **直接丢弃 `WebSocket`**：连接会被干净地关掉，相当于「不告而别」。
- **发送 `Message::Close(Some(CloseFrame { code, reason }))`**：走标准的关闭握手。发送关闭帧后，你仍然可以继续读取消息，但再尝试发送就会出错；如果收到对端的关闭帧，axum 会自动回复关闭帧，不需要你手动呼应。

`CloseFrame` 的结构是：

```rust
pub struct CloseFrame {
    pub code: u16,        // 关闭码，常用值见下表
    pub reason: Utf8Bytes,// 关闭原因，通常是一小段说明文字
}
```

常用关闭码定义在 `axum::extract::ws::close_code` 里：

| 常量 | 值 | 含义 |
|---|---|---|
| `NORMAL` | 1000 | 正常关闭 |
| `AWAY` | 1001 | 一方正在离开（如页面关闭、服务重启） |
| `PROTOCOL` | 1002 | 协议错误 |
| `UNSUPPORTED` | 1003 | 收到无法处理的数据类型（如只支持文本却收到二进制） |
| `STATUS` | 1005 | 保留值，表示「没有携带状态码」 |
| `ABNORMAL` | 1006 | 保留值，表示连接异常关闭（没有关闭帧） |
| `INVALID` | 1007 | 收到的数据与消息类型不符（如文本里不是合法 UTF-8） |
| `POLICY` | 1008 | 违反策略 |
| `SIZE` | 1009 | 消息过大 |
| `EXTENSION` | 1010 | 客户端期望服务器协商了某个扩展，但没有 |
| `ERROR` | 1011 | 服务器遇到意外错误，无法继续 |
| `RESTART` | 1012 | 服务重启 |
| `AGAIN` | 1013 | 服务暂时过载，请稍后重试 |

发送关闭帧的写法：

```rust
use axum::extract::ws::{close_code, CloseFrame, Message, Utf8Bytes, WebSocket};

async fn shutdown(socket: &mut WebSocket) {
    let _ = socket
        .send(Message::Close(Some(CloseFrame {
            code: close_code::NORMAL,
            reason: Utf8Bytes::from_static("Goodbye"),
        })))
        .await;
}
```

## `WebSocketUpgrade` 的配置项

`WebSocketUpgrade` 提供了一组链式方法，用来调整缓冲区、消息大小限制和子协议协商。所有配置都必须在调用 `on_upgrade` 之前完成。

| 方法 | 默认值 | 说明 |
|---|---|---|
| `read_buffer_size(usize)` | 128 KiB | 读缓冲区容量 |
| `write_buffer_size(usize)` | 128 KiB | 写缓冲区达到多少字节才真正刷到底层流；设为 0 表示每条消息立即写出 |
| `max_write_buffer_size(usize)` | 无限制 | 写缓冲区上限；写失败导致缓冲堆积到上限时会形成背压 |
| `max_message_size(usize)` | 64 MiB | 单条消息的最大体积，超过会以 1009 关闭连接 |
| `max_frame_size(usize)` | 16 MiB | 单个帧的最大体积 |
| `accept_unmasked_frames(bool)` | `false` | 是否接受客户端未掩码的帧（RFC 要求客户端必须掩码；一般保持关闭） |
| `protocols(iter)` | 无 | 声明服务器支持的子协议，按优先级从高到低排列 |
| `on_failed_upgrade(callback)` | 静默忽略 | 升级失败时调用的回调 |
| `on_upgrade(callback)` | — | 完成升级并启动回调，返回 `Response` |

示例：限制消息不超过 1 MiB，并关闭「未掩码帧」的宽松模式：

```rust
use axum::extract::ws::{WebSocket, WebSocketUpgrade};
use axum::response::Response;

async fn handler(ws: WebSocketUpgrade) -> Response {
    ws.max_message_size(1024 * 1024)
        .max_frame_size(1024 * 1024)
        .on_upgrade(handle)
}

async fn handle(_socket: WebSocket) {
    // ...
}
```

:::warn 尽早限制消息大小
默认单条消息上限 64 MiB 偏大。如果这个服务面向公网，建议按业务调小 `max_message_size` 和 `max_frame_size`，避免单个连接占用过多内存。
:::

## 子协议协商

有些应用在 WebSocket 之上还有自己的协议约定（例如 GraphQL over WebSocket、MQTT over WebSocket）。客户端会在握手时通过 `Sec-WebSocket-Protocol` 请求头发送一个列表，服务器挑选一个作为响应头返回，这就是**子协议（subprotocol）协商**。

用 `protocols()` 声明服务器支持的协议，**按优先级从高到低排列**；服务器会选择第一个客户端也支持的协议：

```rust
use axum::{
    extract::ws::{WebSocket, WebSocketUpgrade},
    response::Response,
    routing::any,
    Router,
};

let app = Router::new().route("/ws", any(handler));

async fn handler(ws: WebSocketUpgrade) -> Response {
    ws.protocols(["graphql-ws", "graphql-transport-ws"])
        .on_upgrade(|socket| async {
            // 在回调里可以查询最终选中的协议
            println!("选中协议：{:?}", socket.protocol());
            let _ = socket;
        })
}
```

如果需要更灵活的选择逻辑，可以自己检查客户端支持的协议：

- `requested_protocols()`：返回客户端请求的协议列表（迭代器，元素是 `&HeaderValue`）。
- `set_selected_protocol(HeaderValue)`：手动指定选中的协议；如果和 `protocols()` 同时使用，**以最后调用的那个为准**。
- `selected_protocol()`：查看当前已选择的协议。
- 连接建立后，回调里用 `socket.protocol()` 获取最终选中的协议，返回 `Option<&HeaderValue>`。

:::note 客户端可能拒绝
RFC 6455 要求服务器回传的 `Sec-WebSocket-Protocol` 必须是客户端请求过的值，否则部分浏览器会直接关闭连接。所以手动 `set_selected_protocol` 时务必先检查 `requested_protocols()`。
:::

## 升级失败的回调

升级动作发生在后台任务里。如果升级过程失败（例如底层连接提前断开），默认情况下错误会被**静默忽略**。需要记录日志或做监控时，用 `on_failed_upgrade`：

```rust
use axum::extract::ws::WebSocketUpgrade;
use axum::response::Response;

async fn handler(ws: WebSocketUpgrade) -> Response {
    ws.on_failed_upgrade(|error| {
        // error 是 axum::Error，可以打印日志或上报监控
        eprintln!("WebSocket 升级失败：{error}");
    })
    .on_upgrade(|socket| async move {
        // ...
    })
}
```

## 实战：广播聊天室

下面这个例子改编自官方 `examples/chat`：所有连上来的客户端都会收到其他人发的消息。关键点是共享一个 `tokio::sync::broadcast` 通道，每个连接订阅它，并在「读客户端消息」和「读广播消息」两个任务之间二选一。

```rust title="src/main.rs"
use axum::{
    extract::{
        ws::{Message, WebSocket, WebSocketUpgrade},
        State,
    },
    response::{Html, IntoResponse},
    routing::get,
    Router,
};
use futures_util::{sink::SinkExt, stream::StreamExt};
use std::sync::Arc;
use tokio::sync::broadcast;

struct AppState {
    // 广播通道：任意一个客户端发消息，所有订阅者都会收到
    tx: broadcast::Sender<String>,
}

#[tokio::main]
async fn main() {
    let (tx, _) = broadcast::channel::<String>(100);
    let state = Arc::new(AppState { tx });

    let app = Router::new()
        .route("/", get(|| async { Html("<h1>聊天室</h1>") }))
        .route("/ws", get(ws_handler))
        .with_state(state);

    let listener = tokio::net::TcpListener::bind("127.0.0.1:3000")
        .await
        .unwrap();
    axum::serve(listener, app).await.unwrap();
}

async fn ws_handler(
    ws: WebSocketUpgrade,
    State(state): State<Arc<AppState>>,
) -> impl IntoResponse {
    ws.on_upgrade(move |socket| handle_socket(socket, state))
}

async fn handle_socket(socket: WebSocket, state: Arc<AppState>) {
    // 拆成读写两半，分别交给两个任务
    let (mut sender, mut receiver) = socket.split();

    // 先订阅，再开始转发，避免漏掉消息
    let mut rx = state.tx.subscribe();

    // 任务一：把广播通道里的消息写给当前客户端
    let mut send_task = tokio::spawn(async move {
        while let Ok(msg) = rx.recv().await {
            if sender.send(axum::extract::ws::Message::text(msg)).await.is_err() {
                break;
            }
        }
    });

    // 任务二：读取当前客户端的消息，广播给所有人
    let tx = state.tx.clone();
    let mut recv_task = tokio::spawn(async move {
        while let Some(Ok(msg)) = receiver.next().await {
            if let axum::extract::ws::Message::Text(text) = msg {
                // 发送失败只说明当前没有其他订阅者，不影响服务
                let _ = tx.send(format!("客户端说：{text}"));
            }
        }
    });

    // 任意一个任务结束（比如客户端断开），就中止另一个
    tokio::select! {
        _ = &mut send_task => recv_task.abort(),
        _ = &mut recv_task => send_task.abort(),
    }

    let _ = state.tx.send("有人离开了聊天室".to_string());
}
```

几点说明：

- `broadcast::Sender::send` 在没有订阅者时会返回 `Err`，这属于正常情况，忽略即可。
- 两个任务用 `tokio::select!` 互相中止，保证客户端断开后不会留下泄漏的任务。
- 如果你只是想给**某一个**连接推送消息，用前面 actor 模式里的 `mpsc` 通道更合适；`broadcast` 适合「一对多」。

## 测试和调试建议

- 浏览器端调试可以直接用开发者工具里的 `new WebSocket("ws://127.0.0.1:3000/ws")`。
- Rust 端可以用官方示例里的客户端（`examples/websockets`），或者用 `tokio-tungstenite` 写测试客户端。
- 使用 `tracing` + `tower-http` 的 `TraceLayer` 记录握手请求；注意它只能看到升级前的 HTTP 请求，连接建立后的消息需要自己在回调里打日志。
- 部署在反向代理（Nginx 等）后面时，记得转发 `Upgrade` 和 `Connection` 头，并调大代理的读写超时（`proxy_read_timeout`），否则长连接会被代理掐断。

## 本章检查清单

- [ ] 打开 `axum` 的 `ws` feature，路由用 `any(...)` 注册。
- [ ] 处理器返回 `ws.on_upgrade(...)` 的结果；需要请求头、连接地址、状态时在升级前提取并 `move` 进闭包。
- [ ] 需要同时读写时优先用 actor 模式（单任务 + `mpsc` + `select!`）；用 `split()` 时记得处理两个任务的生命周期。
- [ ] 关闭连接用 `Message::Close(Some(CloseFrame { code, reason }))`；`Ping` 会自动回 `Pong`。
- [ ] 按业务调整 `max_message_size`、`max_frame_size` 等限制；需要子协议时用 `protocols([...])`。
