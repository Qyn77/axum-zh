在 axum 中，**处理器（handler）**是一个 `async` 函数：它接受零个或多个[提取器](extract.html)作为参数，并返回一个可以[转换成响应](response.html)的值。

处理器就是应用逻辑所在的地方；axum 应用本质上就是「在处理器之间做路由」。

## 几个处理器示例

```rust
use axum::{body::Bytes, http::StatusCode};

// 立刻返回一个空的 `200 OK` 响应
async fn unit_handler() {}

// 立刻返回 `200 OK`，响应体是纯文本
async fn string_handler() -> String {
    "Hello, World!".to_string()
}

// 缓冲请求体并原样返回。
//
// 这能工作是因为 `Bytes` 实现了 `FromRequest`，所以可以作为提取器使用。
//
// `String` 和 `StatusCode` 都实现了 `IntoResponse`，
// 因此 `Result<String, StatusCode>` 也实现了 `IntoResponse`
async fn echo(body: Bytes) -> Result<String, StatusCode> {
    if let Ok(string) = String::from_utf8(body.to_vec()) {
        Ok(string)
    } else {
        Err(StatusCode::BAD_REQUEST)
    }
}
```

比起直接用 `StatusCode`，更常见的做法是使用一个**中间错误类型**——它最终能转换成 `Response`，这样就能在处理器里使用 `?` 运算符。官方仓库里有两个示例可以参考：

- [`anyhow-error-response`](https://github.com/tokio-rs/axum/blob/main/examples/anyhow-error-response/src/main.rs)：通用的 boxed 错误；
- [`error-handling`](https://github.com/tokio-rs/axum/blob/main/examples/error-handling/src/main.rs)：针对应用定制的详细错误类型。

## 一个函数要满足什么才能当处理器

一个函数要能用作处理器，必须实现 `Handler` trait。axum 为满足以下条件的函数提供了 blanket 实现：

- 是 `async fn`；
- 参数不超过 16 个，且都实现了 `Send`：
  - 除了**最后一个**参数外，其余参数都实现 `FromRequestParts`；
  - 最后一个参数实现 `FromRequest`；
- 返回值实现了 `IntoResponse`；
- 如果用的是闭包，闭包必须实现 `Clone + Send` 且是 `'static`；
- 返回的 future 是 `Send`。最常见的“不小心让 future 变成 `!Send`”的原因，是在 `.await` 期间持有了一个 `!Send` 类型。

:::note 为什么要有 16 个参数的上限
这是 axum 为了在 trait 实现上保持简单而设定的编译期上限。实际业务中几乎不会碰到；如果真的参数特别多，可以把相关的提取器组合进一个自定义提取器（见[自定义提取器](extract.html)）。
:::

## 调试处理器的类型错误

如果你用了一个不太符合 `Handler` 要求的函数，Rust 给出的错误信息往往很含糊。比如你可能会看到：

```text
error[E0277]: the trait bound `fn(bool) -> impl Future {handler}: Handler<_, _>` is not satisfied
   --> src/main.rs:13:44
    |
13  |     let app = Router::new().route("/", get(handler));
    |                                            ^^^^^^^ the trait `Handler<_, _>` is not implemented for `fn(bool) -> impl Future {handler}`
    |
   ::: axum/src/handler/mod.rs:116:8
    |
116 |     H: Handler<T, B>,
    |        ------------- required by this bound in `axum::routing::get`
```

这段错误没有告诉你**为什么**你的函数没有实现 `Handler`。可以用 `axum-macros` crate 提供的 `debug_handler` 过程宏来得到更有用的提示——把 `#[debug_handler]` 加到处理器函数上即可：

```rust
use axum::routing::get;

#[axum_macros::debug_handler]
async fn handler() {
    // ...
}

let app = axum::Router::new().route("/", get(handler));
```

使用 `debug_handler` 需要开启 axum 的 `macros` feature（以及引入 `axum-macros` 依赖）。它会在编译期展开并给出更具体的错误位置，例如「某个参数没有实现 `FromRequestParts`」「future 不是 `Send`，因为跨 `.await` 持有了 `MutexGuard`」等。

:::tip 排查顺序
遇到 `Handler` 不满足时，按这个顺序检查最快：
1. 最后一个参数是不是实现了 `FromRequest`（例如 `String`、`Json<T>`）？
2. 前面的参数是不是都实现了 `FromRequestParts`？
3. 有没有在 `.await` 前拿着 `std::sync::MutexGuard`、`Rc` 等 `!Send` 的值？
4. 返回值是不是实现了 `IntoResponse`？
:::

## 相关章节

- 想了解处理器参数怎么从请求里取出来 → [提取器](extract.html)
- 想了解处理器能返回什么 → [响应](response.html)
- 想让处理器之间共享状态 → [共享状态](state.html)
- 想在处理器前后加逻辑 → [中间件](middleware.html)
