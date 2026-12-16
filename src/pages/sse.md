SSE（Server-Sent Events，服务器发送事件）是一种基于普通 HTTP 长连接的**服务器到客户端的单向推送**协议。相比 WebSocket，它简单得多：服务器只要返回 `Content-Type: text/event-stream`，然后按约定格式一条条写出文本事件，浏览器用 `EventSource` 就能自动接收、自动断线重连。

axum 在 `axum::response::sse` 里提供了三个核心类型：

- **`Sse<S>`**：一个实现了 `IntoResponse` 的响应类型，包装一个事件流 `S`。
- **`Event`**：一条 SSE 事件，可以设置 `data`、`event`、`id`、`retry`、`comment`。
- **`KeepAlive`**：保活配置，在流长时间没有事件时自动插入注释或事件。

## 依赖与启用

SSE 不需要额外的 feature 开关（`Sse` 默认可用；`keep_alive` 依赖默认开启的 `tokio` feature）。不过事件流通常来自 `futures`、`tokio-stream` 等库，所以常见的依赖如下：

```toml title="Cargo.toml"
[dependencies]
axum = "0.8"
tokio = { version = "1", features = ["full"] }
tokio-stream = { version = "0.1", features = ["time", "sync"] } # throttle、ReceiverStream 等
futures-util = "0.3"
serde = { version = "1", features = ["derive"] }
serde_json = "1"
```

## 最小示例

官方文档里的例子：每秒推送一条 `hi!`：

```rust title="src/main.rs"
use axum::{
    response::sse::{Event, KeepAlive, Sse},
    routing::get,
    Router,
};
use futures_util::stream::{self, Stream};
use std::{convert::Infallible, time::Duration};
use tokio_stream::StreamExt as _;

let app = Router::new().route("/sse", get(sse_handler));

async fn sse_handler() -> Sse<impl Stream<Item = Result<Event, Infallible>>> {
    // 构造一个无限流：每秒产生一条 data 为 "hi!" 的事件
    let stream = stream::repeat_with(|| Event::default().data("hi!"))
        .map(Ok)
        .throttle(Duration::from_secs(1));

    // 同时开启默认保活：每 15 秒没有事件时发送一条注释
    Sse::new(stream).keep_alive(KeepAlive::default())
}
```

`Sse<S>` 对 `S` 的要求是：

- `S` 实现了 `Stream<Item = Result<Event, E>>`（也就是 `TryStream<Ok = Event>`），且 `Send + 'static`；
- 错误类型 `E` 可以转换成 `BoxError`（例如 `Infallible`、`std::io::Error`、`anyhow::Error` 都满足）。

响应头会自动设置 `content-type: text/event-stream` 和 `cache-control: no-cache`。事件流结束（返回 `None`）时，响应体随之结束，连接关闭。

## `Event`：构造事件负载

`Event` 采用链式构建，`Event::default()` 创建空事件。每个 setter 对应 SSE 协议里的一个字段：

| 方法 | 写入线上格式 | 说明 |
|---|---|---|
| `.data(s)` | `data: s` | 设置事件数据；`s` 会按换行自动拆成多行 `data:` |
| `.json_data(&value)?` | `data: {"..."}` | 把值序列化为 JSON 后作为 `data`，返回 `Result<Event, Error>` |
| `.event("update")` | `event: update` | 设置事件名，对应浏览器 `addEventListener("update", ...)` |
| `.id("42")` | `id: 42` | 设置事件 ID，对应 `MessageEvent.lastEventId` |
| `.retry(dur)` | `retry: 5000` | 告诉客户端断线后至少等待多少毫秒再重连（单位换算成毫秒） |
| `.comment("ping")` | `: ping` | 注释行，客户端会忽略；可多次调用 |
| `Event::raw(bytes)` | 原样输出 | 绕过所有格式化，直接写出给定字节（需自己包含结束空行） |

### 数据类方法

```rust
use axum::response::sse::Event;
use serde::Serialize;
use std::time::Duration;

#[derive(Serialize)]
struct Reading {
    sensor: &'static str,
    value: f32,
}

// 一条完整事件：事件名 + ID + 数据
let event = Event::default()
    .event("reading")
    .id("1001")
    .data("温度 23.5℃");

// JSON 数据：json_data 可能失败（比如自定义 Serialize 报错），所以返回 Result
let event = Event::default()
    .event("reading")
    .json_data(Reading { sensor: "living-room", value: 23.5 })
    .unwrap();

// 提示客户端断线后 5 秒再重连
let event = Event::default().retry(Duration::from_secs(5)).data("retry hint");

// 注释行，常用于保活；可以多次调用追加多条
let event = Event::default().comment("keep-alive").data("still here");

// 反例（会 panic）：data 只能写一次
// let bad = Event::default().data("a").data("b");
```

需要记住几条**会 panic** 的规则（来自官方文档）：

- `data` / `json_data`：同一条事件里只能设置一次，重复设置会 panic。
- `event`、`id`、`retry`：各自只能调用一次，且 `event` 和 `id` 的值里不能包含换行符或回车；`id` 也不能包含空字符 `\0`。
- `comment`：可以调用多次，但注释内容里不能有换行或回车。
- `data` 的内容里如果有换行（`\n`、`\r\n` 或单独的 `\r`），会自动拆成多行 `data: `，这是 SSE 规范的行为。
- `data` 为空的事件会被浏览器忽略，发之前确认数据非空。

### 原始字节：`Event::raw`

如果客户端不按标准 SSE 格式解析，或者你手里已经有序列化好的完整事件文本，可以用 `Event::raw` 直接控制写出的字节——**不会**自动加 `data: ` 前缀，也不会补结尾空行：

```rust
use axum::response::sse::Event;

// 需要自己保证格式完整，包括结尾的空行
let event = Event::raw("data: hi\n\n");
```

`Sse` 仍然会负责设置响应头，并且 `KeepAlive` 依然生效（发送任何事件都会重置保活计时器）。

:::note 也可以把它当写入器用
`Event::into_data_writer()` 返回的 `EventDataWriter` 实现了 `std::fmt::Write`，可以配合 `write!` / `writeln!` 一点点写 `data` 字段，最后 `into_event()` 还原成 `Event`。适合在 `Display` 实现里复用格式化逻辑。
:::

## `KeepAlive`：保活

长连接如果长时间没有数据，中间的代理、负载均衡器或浏览器可能认为连接已经死掉而断开。`KeepAlive` 会在流**静默超过设定间隔**时自动插入一条事件（默认是一条空注释 `:`），并且每当正常事件发出时都会重置计时。

| 方法 | 默认值 | 说明 |
|---|---|---|
| `KeepAlive::new()` / `KeepAlive::default()` | — | 间隔 15 秒，内容为空注释 |
| `.interval(Duration)` | 15 秒 | 自定义保活间隔 |
| `.text("...")` | — | 把保活内容改为一条注释文本（内部是 `Event::comment`） |
| `.event(Event)` | — | 用自定义事件作为保活内容 |

```rust
use axum::response::sse::{Event, KeepAlive, Sse};
use futures_util::stream::{self, Stream};
use std::{convert::Infallible, time::Duration};

async fn handler() -> Sse<impl Stream<Item = Result<Event, Infallible>>> {
    let stream = stream::once(async { Ok(Event::default().data("hello")) });

    Sse::new(stream).keep_alive(
        KeepAlive::new()
            .interval(Duration::from_secs(10))
            .text("keep-alive"),
    )
}
```

注意：保活事件只有在 `KeepAlive` 间隔内**没有任何事件**发出时才会插入；它不会和你的正常事件抢着发。

## 事件流从哪里来

`Sse` 只要求一个 `Stream<Item = Result<Event, E>>`。常见来源有四类：

### 1. 现成的迭代器 / 重复流

`futures_util::stream::iter`、`repeat_with`、`repeat`、`once` 等，适合定时推送、mock 数据。上面的最小示例就是这种。

### 2. 用 `tokio::sync::mpsc` 通道驱动

这是实际项目里最常用的模式：业务逻辑（定时任务、消息队列消费者、其他请求）往通道里发 `Event`，处理器把接收端包装成流。

```rust
use axum::response::sse::{Event, KeepAlive, Sse};
use futures_util::StreamExt;
use std::{convert::Infallible, time::Duration};
use tokio_stream::wrappers::ReceiverStream;

async fn sse_handler() -> Sse<impl futures_util::Stream<Item = Result<Event, Infallible>>> {
    let (tx, rx) = tokio::sync::mpsc::channel::<Event>(16);

    // 后台任务：每秒产生一条事件
    tokio::spawn(async move {
        let mut ticker = tokio::time::interval(Duration::from_secs(1));
        loop {
            ticker.tick().await;
            // 客户端断开后接收端被 drop，send 返回 Err，任务自动退出
            if tx
                .send(Event::default().event("tick").data("tick"))
                .await
                .is_err()
            {
                break;
            }
        }
    });

    let stream = ReceiverStream::new(rx).map(Ok::<_, Infallible>);
    Sse::new(stream).keep_alive(KeepAlive::default())
}
```

### 3. 从广播通道订阅

多个客户端同时监听同一个数据源时，用 `tokio::sync::broadcast` + `tokio_stream::wrappers::BroadcastStream`。`BroadcastStream` 的 `Item` 是 `Result<T, BroadcastStreamRecvError>`（落后太多会收到 `Lagged` 错误），可以转成 SSE 事件或直接忽略该条：

```rust
use axum::response::sse::{Event, Sse};
use futures_util::StreamExt;
use tokio_stream::wrappers::BroadcastStream;

async fn sse_handler(
    rx: tokio::sync::broadcast::Receiver<String>,
) -> Sse<impl futures_util::Stream<Item = Result<Event, std::convert::Infallible>>> {
    let stream = BroadcastStream::new(rx).filter_map(|msg| async move {
        match msg {
            Ok(text) => Some(Ok(Event::default().data(text))),
            // 客户端消费太慢，跳过落后的消息
            Err(_) => None,
        }
    });

    Sse::new(stream)
}
```

### 4. `async-stream` 或自定义 `Stream`

需要复杂的状态机时，可以用 `async-stream`  crate 的 `stream!` 宏，或者自己实现 `Stream`。只要保证产出 `Result<Event, E>` 即可。

## 客户端怎么收

浏览器原生支持 SSE：

```html
<script>
  // 浏览器会自动重连；服务器返回的 retry 字段可作为重连间隔提示
  const source = new EventSource("/sse");

  // 未指定 event 名的事件会触发 message
  source.onmessage = (event) => {
    console.log("message:", event.data);
  };

  // 对应 Event::default().event("reading")
  source.addEventListener("reading", (event) => {
    console.log("reading:", event.data, "id:", event.lastEventId);
  });

  source.onerror = () => {
    console.warn("连接出错，浏览器会按 retry 间隔自动重连");
  };

  // 客户端主动关闭
  // source.close();
</script>
```

命令行调试可以用 `curl -N http://127.0.0.1:3000/sse`（`-N` 关闭缓冲，实时看到事件）。

## 断开连接与资源清理

SSE 是长连接，**客户端随时可能断开**。axum 的处理方式很自然：客户端断开后，hyper 会丢弃响应体，`Sse` 内部的流随后被 drop。

这意味着：

- 如果你用 `mpsc` 通道驱动，接收端被 drop 后 `tx.send(...)` / `tx.closed()` 会返回错误或就绪，后台任务据此退出即可（上面的例子就是这样）。
- 如果你在 `stream!` 宏或 `unfold` 里持有资源（比如数据库游标、订阅句柄），`Drop` 实现会在流被丢弃时执行，可以把清理逻辑放在那里。
- 不要用无界循环 + 无限缓冲的通道，否则慢客户端连接一直不读，内存会越积越多。

:::warn 中间层缓冲会毁掉实时性
Nginx 默认会缓冲上游响应，导致事件攒成一批才发给浏览器。使用 SSE 时通常要在 Nginx 配置里关闭缓冲（`proxy_buffering off;`），或者在响应里加 `X-Accel-Buffering: no` 头。另外 HTTP/1.1 下浏览器对同域名最多约 6 个并发连接，每个页面开太多 SSE 连接会卡住其他请求。
:::

## SSE 还是 WebSocket？

| 对比项 | SSE | WebSocket |
|---|---|---|
| 通信方向 | 服务器 → 客户端**单向** | **双向**全双工 |
| 协议 | 纯 HTTP 文本流 | 通过 HTTP 握手后升级为独立协议（WebSocket 帧） |
| 数据格式 | UTF-8 文本（`data:` 等字段） | 文本或二进制帧 |
| 自动重连 | **浏览器内置**，支持 `retry` 和 `Last-Event-ID` | 需要自己实现 |
| 代理 / 防火墙 | 就是普通 HTTP，穿透性好 | 需要代理转发 `Upgrade` 头 |
| 典型场景 | 通知、行情、进度、日志、AI 流式输出 | 聊天、协作编辑、游戏、需要二进制或低延迟双向交互 |

一句话：**只需要服务器单向推送，优先 SSE**；需要双向交互或二进制帧，再上 WebSocket。

## 测试 SSE

SSE 的响应体是一个不会结束（或很久才结束）的流，所以测试时通常只取前几条事件：

- 用 `reqwest` 发请求，拿到 `bytes_stream()`，再配合 `eventsource-stream` 等库解析事件（官方 `examples/sse` 的测试就是这么做的）。
- 用 `tower::ServiceExt::oneshot` 直接调用 `Router` 也可以，但需要自己驱动响应体并限制读取的字节数，避免测试挂起。更简单的做法是对「生成事件的流」本身做单元测试，而不是测整个 HTTP 层。

想参考完整可运行代码，可以看官方仓库的 `examples/sse`；本章示例都取自该示例与 `axum::response::sse` 的文档注释。

## 本章检查清单

- [ ] 处理器返回 `Sse::new(stream)`，`stream` 的元素类型是 `Result<Event, E>`。
- [ ] 用 `Event::default().data(...)` / `.json_data(...)` 构造数据，注意每个字段只能设置一次。
- [ ] 长时间无事件时配置 `KeepAlive`，间隔应小于代理的空闲超时。
- [ ] 用 `mpsc` / `broadcast` 驱动流时，正确处理接收端关闭后的退出。
- [ ] 部署时确认反向代理没有缓冲 SSE 响应。
