带文件上传的 HTML 表单会以 `multipart/form-data` 格式提交请求体：每个字段用一段边界（boundary）分隔，各自带自己的头部（字段名、文件名、内容类型）。axum 内置了 `axum::extract::Multipart` 提取器来解析这种请求，底层基于 `multer` 0.5。

这一章讲清楚：怎么启用、怎么逐个字段读取、怎么流式保存大文件、默认 2MB 限制怎么改，以及出错时状态码是怎么来的。

## 启用 `multipart` feature

`Multipart` 默认关闭，需要显式启用：

```toml title="Cargo.toml"
[dependencies]
axum = { version = "0.8", features = ["multipart"] }
tokio = { version = "1", features = ["full"] }  # 涉及异步读取和文件写入
```

另外前端表单必须设置正确的 `enctype`，否则浏览器会按普通 URL 编码提交，`Multipart` 提取器会返回 400：

```html
<form action="/upload" method="post" enctype="multipart/form-data">
  <input type="text" name="note" placeholder="备注" />
  <input type="file" name="avatar" />
  <button type="submit">上传</button>
</form>
```

## 最小示例

```rust title="src/main.rs"
use axum::{
    extract::Multipart,
    routing::post,
    Router,
};

async fn upload(mut multipart: Multipart) {
    // 逐个取出字段；每拿到一个字段就完整消费它，再取下一个
    while let Some(mut field) = multipart.next_field().await.unwrap() {
        let name = field.name().unwrap_or("<无名字段>").to_string();
        let data = field.bytes().await.unwrap();

        println!("字段 `{name}` 的长度是 {} 字节", data.len());
    }
}

let app = Router::new().route("/upload", post(upload));
```

`next_field()` 返回 `Result<Option<Field>, MultipartError>`：

- `Ok(Some(field))`：拿到下一个字段；
- `Ok(None)`：所有字段读完了；
- `Err(err)`：解析或读取过程中出错（格式错误、超出大小限制、底层流出错等）。

`Field` 是一个**借用 `Multipart` 的临时值**（带生命周期），它实现了 `Stream<Item = Result<Bytes, MultipartError>>`，可以通过 `chunk()` 一块块读，也可以用 `bytes()` / `text()` 一次性读完。**读完后这个字段就失效了，必须丢弃后（或离开作用域后）才能取下一个字段**——这一点由 Rust 的生命周期在编译期强制保证。

:::warn 必须放在参数列表最后
`Multipart` 实现了 `FromRequest`，需要**消耗整个请求体**。如果处理器还有多个参数，`Multipart` 必须是最后一个，否则编译器会报 trait 约束不满足。提取器顺序规则见[提取器](extract.html)。
:::

## `Field` 的常用方法

| 方法 | 返回 | 说明 |
|---|---|---|
| `name()` | `Option<&str>` | 字段名，来自 `Content-Disposition: form-data; name="..."` |
| `file_name()` | `Option<&str>` | 文件名，来自 `Content-Disposition` 里的 `filename="..."`；普通文本字段为 `None` |
| `content_type()` | `Option<&str>` | 该字段的 `Content-Type`，例如 `image/png`、`text/plain; charset=utf-8` |
| `headers()` | `&HeaderMap` | 该字段的全部头部 |
| `text()` | `Result<String, MultipartError>` | 把整个字段读成 UTF-8 字符串（消费字段） |
| `bytes()` | `Result<Bytes, MultipartError>` | 把整个字段读成字节（消费字段） |
| `chunk()` | `Result<Option<Bytes>, MultipartError>` | 读下一块；字段读完返回 `None`；需要 `&mut self` |

区分「文本字段」和「文件字段」最直接的办法就是看 `file_name()` 是否为 `Some`：普通输入框只有 `name`，文件选择框两者都有。

```rust
use axum::extract::Multipart;

async fn inspect(mut multipart: Multipart) -> Result<String, String> {
    let mut report = String::new();

    while let Some(field) = multipart.next_field().await.map_err(|e| e.to_string())? {
        let name = field.name().unwrap_or_default().to_string();
        let file_name = field.file_name().map(str::to_string);
        let content_type = field.content_type().map(str::to_string);

        report.push_str(&format!(
            "字段={name} 文件名={file_name:?} 类型={content_type:?}\n"
        ));
    }

    Ok(report)
}
```

## 大文件：边读边写，而不是一次读进内存

`field.bytes()` 会把整个字段先读进内存，适合小文件。如果是几十 MB 以上的上传，应该用 `chunk()` 循环读一块、写一块，内存占用只和块大小有关，与文件总大小无关：

```rust
use axum::extract::{Multipart, multipart::MultipartError};
use tokio::io::AsyncWriteExt;

async fn save_file(mut multipart: Multipart) -> Result<(), (axum::http::StatusCode, String)> {
    while let Some(mut field) = multipart.next_field().await.map_err(to_err)? {
        // 只处理带文件名的字段
        let Some(file_name) = field.file_name().map(str::to_string) else {
            continue;
        };

        // 用 UUID 或时间戳重命名，避免重名覆盖；这里演示直接写入临时文件
        let path = format!("/tmp/upload-{file_name}");
        let mut file = tokio::fs::File::create(&path)
            .await
            .map_err(|e| (axum::http::StatusCode::INTERNAL_SERVER_ERROR, e.to_string()))?;

        // 一块一块地读，一块一块地写
        while let Some(chunk) = field.chunk().await.map_err(to_err)? {
            file.write_all(&chunk)
                .await
                .map_err(|e| (axum::http::StatusCode::INTERNAL_SERVER_ERROR, e.to_string()))?;
        }
        file.flush().await.ok();

        println!("已保存 {path}");
    }

    Ok(())
}

fn to_err(err: MultipartError) -> (axum::http::StatusCode, String) {
    (err.status(), err.body_text())
}
```

安全提醒：**不要直接信任客户端传来的 `file_name` 拼路径**，否则可能被 `../../etc/passwd` 之类的路径穿越攻击。至少在写入前用 `std::path::Path::new(&file_name).file_name()` 取纯文件名，更稳妥的做法是后端生成随机文件名，数据库里再记录原始文件名。

## 默认 2MB 限制与调整方式

为了安全起见，`Multipart` 默认把请求体大小限制在 **2 MB**。超过后在读取字段时返回错误，状态码是 `413 Payload Too Large`，响应体文本是 `Request payload is too large`。

这个限制由 `DefaultBodyLimit` 控制，它对所有「通过 `with_limited_body` 读取请求体」的提取器（`Json`、`Form`、`Bytes`、`String`、`Multipart` 等）都生效：

```rust
use axum::{
    extract::{DefaultBodyLimit, Multipart},
    routing::post,
    Router,
};

let app = Router::new()
    .route("/upload", post(upload))
    // 把这个路由的默认体积上限调到 50 MiB
    .layer(DefaultBodyLimit::max(50 * 1024 * 1024));

// 或者完全关闭默认限制（不推荐：需要自己在别处限流）
// let app = Router::new().route("/upload", post(upload)).layer(DefaultBodyLimit::disable());
```

也可以挂在单个路由上：

```rust
let app = Router::new()
    .route(
        "/upload",
        post(upload).layer(DefaultBodyLimit::max(50 * 1024 * 1024)),
    );
```

:::warn 限制是整体的，不是每个字段的
`DefaultBodyLimit` 限制的是**整个请求体**，`Multipart` 并没有内置「单个文件最大多少」的选项。如果你需要限制单个字段的大小，可以在 `chunk()` 循环里自己计数，超过阈值就提前返回 413（此时连接会被关闭，不会读完剩余部分）。
:::

## 错误类型与状态码

`Multipart` 相关的错误分两层：

1. **`MultipartRejection`**：提取器本身的拒绝类型，只有一种情况——`Content-Type` 头缺失、不是 `multipart/form-data`，或者找不到合法的 `boundary`，对应 `InvalidBoundary`，状态码 **400 Bad Request**。
2. **`MultipartError`**：进入处理器之后，`next_field()` / `chunk()` / `bytes()` / `text()` 返回的错误。它提供两个方法：
   - `status()`：应该返回给客户端的状态码；
   - `body_text()`：对应的响应体文本；
   - 它本身也实现了 `IntoResponse`，所以处理器可以直接返回 `Result<T, MultipartError>`。

| 错误场景 | 状态码 |
|---|---|
| 缺少 `Content-Type`、boundary 不合法 | 400 Bad Request |
| 表单格式错误、头部解码失败、字段数据不完整、流提前结束 | 400 Bad Request |
| 字段或请求流超过大小限制（包括 `DefaultBodyLimit`） | 413 Payload Too Large |
| 底层读取失败（网络错误、I/O 错误） | 500 Internal Server Error |

下面是一个直接利用 `IntoResponse` 的错误处理写法：

```rust
use axum::extract::{Multipart, multipart::MultipartError};
use axum::routing::post;
use axum::Router;

async fn upload(mut multipart: Multipart) -> Result<String, MultipartError> {
    let mut total = 0;

    while let Some(mut field) = multipart.next_field().await? {
        while let Some(chunk) = field.chunk().await? {
            total += chunk.len();
        }
    }

    Ok(format!("共收到 {total} 字节"))
}

let app = Router::new().route("/upload", post(upload));
```

`?` 把错误直接往上抛，axum 会用 `MultipartError` 的 `IntoResponse` 实现生成带正确状态码和文本的响应。如果想返回自定义的 JSON 错误结构，可以用 `axum_extra::extract::WithRejection` 替换拒绝类型，见 [axum-extra](axum-extra.html) 一章。

## 用 curl 或 Rust 客户端测试

没有浏览器表单时，用 `curl` 的 `-F` 最方便：

```bash
# 文本字段 + 文件字段
curl -F "note=hello" -F "avatar=@./photo.png" http://127.0.0.1:3000/upload

# 指定字段的 Content-Type
curl -F "avatar=@./photo.png;type=image/png" http://127.0.0.1:3000/upload

# 查看实际发出的请求体
curl -v -F "note=hello" http://127.0.0.1:3000/upload
```

在 Rust 测试里（例如结合[测试](testing.html)一章的 `oneshot`），可以用 `reqwest` 的 `multipart::Form` 构造请求体，再转成 `Body` 发给 `Router`。

## 与 `axum-extra` 的 `Multipart` 怎么选

`axum-extra` 里也有一个 `Multipart`（需要 `multipart` feature），接口几乎一样，区别在于**字段独占性**的保证方式：

| | `axum::extract::Multipart` | `axum_extra::extract::Multipart` |
|---|---|---|
| 字段独占检查 | 编译期，通过生命周期限制 | 运行时，若前一个 `Field` 未释放就取下一个会返回错误 |
| `Field` 能否 `'static` | 不能，借用 `Multipart` | 可以，更方便丢进 `tokio::spawn` 或 `'static` 回调 |
| 推荐场景 | 一般的循环逐字段处理 | 需要把 `Field` 传给异步任务、不想处理生命周期时 |

一般项目用 axum 自带的就够了；如果遇到「`Field` 借用导致编译不过」的情况，再考虑 `axum-extra` 版本。

## 和普通表单（`Form`）的区别

- `application/x-www-form-urlencoded` 或 `application/json`：用 axum 自带的 `Form` / `Json` 提取器，整个请求体反序列化成一个结构体。
- `multipart/form-data`：用 `Multipart`，逐个字段读取。它**不能**直接用 `#[derive(Deserialize)]` 的结构体反序列化，需要自己循环收集字段，或者把字段读出来后再拼成结构体。

## 本章检查清单

- [ ] 开启 `axum` 的 `multipart` feature，表单设置 `enctype="multipart/form-data"`。
- [ ] `Multipart` 放在处理器参数最后一位。
- [ ] 大文件用 `chunk()` 流式读写，不要一次性 `bytes()`。
- [ ] 按业务用 `DefaultBodyLimit::max(...)` 调整体积上限，并自己限制单文件大小。
- [ ] 不直接信任客户端文件名；错误统一通过 `MultipartError::status()` 与 `body_text()` 返回。
