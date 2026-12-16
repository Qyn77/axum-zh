路由解决的问题只有一个：**哪个路径、哪种 HTTP 方法，交给哪个处理器或服务处理**。在 axum 里，这件事由 `Router` 完成。

## 最基础的路由

```rust
use axum::{Router, routing::get};

let app = Router::new()
    .route("/", get(root))
    .route("/foo", get(get_foo).post(post_foo))
    .route("/foo/bar", get(foo_bar));

async fn root() {}
async fn get_foo() {}
async fn post_foo() {}
async fn foo_bar() {}
```

`Router::new()` 创建的路由器默认对所有请求返回 `404 Not Found`。每调用一次 `.route(path, method_router)`，就登记一条「路径 + 方法路由器」的映射。

:::note 方法路由器（MethodRouter）
`get(...)`、`post(...)`、`delete(...)`、`any(...)` 等函数返回的是 `MethodRouter`。它本身也是一个服务，可以链式接多个方法：`get(get_foo).post(post_foo)`。
:::

## 静态路径

```text
/
/foo
/users/123
```

如果请求路径与 `path` 完全一致，就会调用对应的服务。

## 路径捕获（Captures）

路径中可以包含形如 `/{key}` 的片段：它匹配任意**单个**路径段，并把捕获到的值存到名字 `key` 下。除了非法路径 `//` 之外，捕获到的值允许是零长度。

每个路径段最多只能有一个捕获，但捕获前后可以有静态前缀或后缀。例如：

```text
/{key}
/users/{id}
/users/{id}/tweets
/avatars/{id}.jpg
/avatars/{id}.png
```

捕获到的值用 `Path` 提取器取出：

```rust
use axum::{Router, routing::get, extract::Path};

let app = Router::new().route("/users/{id}", get(show_user));

async fn show_user(Path(id): Path<u64>) {
    // ...
}
```

:::warn 捕获不能做类型或正则约束
axum 无法创建“只匹配数字”或“只匹配某个正则”的路径段，你必须自己在处理器里校验/解析。另外，如果想知道“匹配到的路由模式”而不是实际路径，可以用 `MatchedPath` 提取器。
:::

### 空捕获与混合规则

- 捕获不能为空：例如 `/a/` 不会匹配 `/a/{capture}`，`/.png` 不会匹配 `/{image}.png`。
- 你可以使用「带静态前缀的捕获」或「带静态后缀的捕获」，或者「同时带前缀和后缀的单个捕获」，但**这几种捕获不能混用**；它们可以和静态路由以及独立的 `/{key}` 捕获混用。
- 当多个模式都能匹配时：**静态段优先**，其次是静态前缀或后缀最长的捕获。

合法的混合路由集合示例：

```text
/logo.png, /author.jpg, /{id}.png, /{id}.jpg, /{other_file}
不能同时添加 /old-{id}.png 或 /post-{id}

/logo.png, /avatar-{id}.jpg, /{other_file}
不能同时添加 /{id}.jpg, /avatar-{id}.png
```

匹配是**逐层路径段**进行的：只要某个路径整体能匹配（哪怕是因为通配符），就会选它。比如请求 `/foobar/baz` 时：

```text
/foobar/{*wildcard}
/foo{wildcard}/baz
```

axum 会选第一条——因为它在最左边出现差异的路径段上匹配得更好，而且整条路径也能匹配。

## 通配符（Wildcards）

路径可以以 `/{*key}` 结尾，匹配**所有剩余路径段**，并把捕获到的内容存到 `key` 下：

```text
/{*key}
/assets/{*path}
/{id}/{repo}/{*tree}
```

注意 `/{*key}` **不匹配空段**：

- `/{*key}` 不匹配 `/`，但匹配 `/a`、`/a/` 等。
- `/x/{*key}` 不匹配 `/x` 或 `/x/`，但匹配 `/x/a`、`/x/a/` 等。

通配符同样用 `Path` 提取：

```rust
use axum::{
    Router,
    routing::get,
    extract::Path,
};

let app: Router = Router::new().route("/{*key}", get(handler));

async fn handler(Path(path): Path<String>) -> String {
    path
}
```

:::warn 通配符不包含前导斜杠
对于路由 `/foo/{*rest}` 和实际路径 `/foo/bar/baz`，`rest` 的值是 `bar/baz`，不含开头的 `/`。
:::

## 同一路径接受多种方法

可以一次性链式写好：

```rust
use axum::{Router, routing::{get, delete}, extract::Path};

let app = Router::new().route(
    "/",
    get(get_root).post(post_root).delete(delete_root),
);

async fn get_root() {}
async fn post_root() {}
async fn delete_root() {}
```

也可以分多次 `.route()` 逐个添加（axum 会把它们合并到同一路径的方法路由器上）：

```rust
let app = Router::new()
    .route("/", get(get_root))
    .route("/", post(post_root))
    .route("/", delete(delete_root));
```

## 完整示例

```rust
use axum::{Router, routing::{get, delete}, extract::Path};

let app = Router::new()
    .route("/", get(root))
    .route("/users", get(list_users).post(create_user))
    .route("/users/{id}", get(show_user))
    .route("/api/{version}/users/{id}/action", delete(do_users_action))
    .route("/assets/{*path}", get(serve_asset));

async fn root() {}
async fn list_users() {}
async fn create_user() {}
async fn show_user(Path(id): Path<u64>) {}
async fn do_users_action(Path((version, id)): Path<(String, u64)>) {}
async fn serve_asset(Path(path): Path<String>) {}
```

:::warn 路由冲突会 panic
- 如果新路由与已有路由重叠，`.route()` 会 **panic**。例如两次注册 `"/"` 且都是 `get(...)`。
- 但静态路由 `/foo` 和动态路由 `/{key}` **不算重叠**，并且 `/foo` 优先。
- 如果 `path` 为空、或不以 `/` 开头（比如 `"Cargo.lock"`），也会 panic。
- 用 `Router::nest` 嵌套时，被嵌套的路径仍然是相对片段，必须以 `/` 开头（写 `"/Cargo.lock"` 而不是 `"Cargo.lock"`）。
:::

## 路由到任意 Service

除了处理器，`Router` 也可以直接路由到一个 `tower::Service`：

- `Router::route_service(path, service)`：接受任何 `Service<Request>`，其响应实现 `IntoResponse`，**错误类型必须是 `Infallible`**；所有 HTTP 方法都会转发给它。
- 也可以配合 `.route()` 使用 `get_service(service)`、`post_service(service)`、`any_service(service)` 等，只匹配特定方法。

```rust
use axum::{
    Router,
    body::Body,
    routing::any_service,
    extract::Request,
};
use http::Response;
use std::convert::Infallible;
use tower::service_fn;
use tower_http::services::ServeFile;

let app = Router::new()
    .route(
        "/",
        // `route` 接收的是 `MethodRouter`。`any_service` 匹配所有方法；
        // 用 `get_service` / `post_service` / ... 可以只匹配特定方法。
        any_service(service_fn(|_: Request| async {
            let res = Response::new(Body::from("Hi from `/`"));
            Ok::<_, Infallible>(res)
        })),
    )
    .route_service(
        "/foo",
        // `route_service` 接收任意 `Service<Request>`，响应实现 `IntoResponse` 即可。
        service_fn(|req: Request| async move {
            let body = Body::from(format!("Hi from `{} /foo`", req.method()));
            let res = Response::new(body);
            Ok::<_, Infallible>(res)
        }),
    )
    .route_service(
        // tower-http 提供的服务用法完全一样
        "/static/Cargo.toml",
        ServeFile::new("Cargo.toml"),
    );
```

:::warn 两个坑
1. 这样路由到任意服务会涉及**背压（backpressure）**问题，详见[中间件一章的说明](middleware.html#sec-13)。
2. 如果传给 `route_service` 的是另一个 `Router`，会 panic——嵌套路由请用 `Router::nest`。
:::

## 嵌套路由：nest

`Router::nest(prefix, router)` 把一个路由器挂到某个路径前缀下，方便把应用拆成小块再组合：

```rust
use axum::{
    routing::{get, post},
    Router,
};

let user_routes = Router::new().route("/{id}", get(|| async {}));

let team_routes = Router::new().route("/", post(|| async {}));

let api_routes = Router::new()
    .nest("/users", user_routes)
    .nest("/teams", team_routes);

let app = Router::new().nest("/api", api_routes);

// 这个应用现在能接受：
// - GET /api/users/{id}
// - POST /api/teams
```

### URI 会被改写

被嵌套的路由**看不到原始请求 URI**，看到的是剥掉匹配前缀之后的 URI。这是为了让静态文件服务之类的功能正常工作。如果确实需要原始 URI，用 `OriginalUri` 提取器。

### 外层路由的捕获也会被带上

当 `nest` 与动态路由一起使用时要注意：`Path` 提取器也会捕获外层路由中的参数：

```rust
use axum::{
    extract::Path,
    routing::get,
    Router,
};
use std::collections::HashMap;

async fn users_get(Path(params): Path<HashMap<String, String>>) {
    // 尽管 users_api 只显式抓了 `id`，但 `version` 和 `id` 都被捕获了
    let version = params.get("version");
    let id = params.get("id");
}

let users_api = Router::new().route("/users/{id}", get(users_get));

let app = Router::new().nest("/{version}/api", users_api);
```

如果只想要内层路由器捕获的参数，用 `InnerPath` 提取器。

### 与通配符路由的区别

嵌套路由和通配符路由很像，区别在于：通配符路由仍然看到完整 URI，而嵌套路由的前缀会被剥掉：

```rust
use axum::{routing::get, http::Uri, Router};

let nested_router = Router::new()
    .route("/", get(|uri: Uri| async {
        // `uri` 里不会包含 `/bar`
    }));

let app = Router::new()
    .route("/foo/{*rest}", get(|uri: Uri| async {
        // `uri` 里会包含 `/foo`
    }))
    .nest("/bar", nested_router);
```

另外，通配符路由 `/foo/{*rest}` 不匹配 `/foo` 或 `/foo/`，而挂在 `/foo` 上的嵌套路由器两者都能匹配（走已配置的处理器或 fallback）。

:::note `/foo` 与 `/foo/`
在 `/foo` 处嵌套时，`/foo` 和 `/foo/` 是两条不同的路由，可以配置成不同行为。未做额外配置时，根路由会被注册，带斜杠的路径交给 fallback 处理。
:::

### 嵌套路由器的 fallback 继承

如果内层路由器没有自己的 fallback，它会**继承外层路由器的 fallback**：

```rust
use axum::{routing::get, http::StatusCode, handler::Handler, Router};

async fn fallback() -> (StatusCode, &'static str) {
    (StatusCode::NOT_FOUND, "Not Found")
}

let api_routes = Router::new().route("/users", get(|| async {}));

let app = Router::new()
    .nest("/api", api_routes)
    .fallback(fallback);
```

请求 `GET /api/not-found` 会进入 `api_routes`，但那里没有匹配的路由、也没有自己的 fallback，于是调用外层路由器的 `fallback`。

如果内层路由器有自己的 fallback，外层的 fallback 就不会被继承：

```rust
use axum::{
    routing::get,
    http::StatusCode,
    handler::Handler,
    Json,
    Router,
};

async fn fallback() -> (StatusCode, &'static str) {
    (StatusCode::NOT_FOUND, "Not Found")
}

async fn api_fallback() -> (StatusCode, Json<serde_json::Value>) {
    (
        StatusCode::NOT_FOUND,
        Json(serde_json::json!({ "status": "Not Found" })),
    )
}

let api_routes = Router::new()
    .route("/users", get(|| async {}))
    .fallback(api_fallback);

let app = Router::new()
    .nest("/api", api_routes)
    .fallback(fallback);
```

此时 `GET /api/not-found` 会走到 `api_fallback`。

### 带状态的嵌套

用 `nest` 组合两个 `Router` 时，它们必须是**相同的状态类型**。如果状态类型不同，可以先用 `Router::with_state` 给内层路由器提供状态，让类型对齐：

```rust
use axum::{
    Router,
    routing::get,
    extract::State,
};

#[derive(Clone)]
struct InnerState {}

#[derive(Clone)]
struct OuterState {}

async fn inner_handler(state: State<InnerState>) {}

let inner_router = Router::new()
    .route("/bar", get(inner_handler))
    .with_state(InnerState {});

async fn outer_handler(state: State<OuterState>) {}

let app = Router::new()
    .route("/", get(outer_handler))
    .nest("/foo", inner_router)
    .with_state(OuterState {});
```

注意：内层路由器仍会继承外层的 fallback（如果它自己没有 fallback）。

### nest 的 panic 条件

- 路由与已有路由重叠；
- `path` 中含有通配符 `*`；
- `path` 不以 `/` 开头（包括空路径）；
- `path` 以 `/` 结尾。

## 合并路由：merge

`Router::merge(other)` 把另一个路由器的**路径和 fallback** 合并进来：

```rust
use axum::{
    routing::get,
    Router,
};

let user_routes = Router::new()
    .route("/users", get(users_list))
    .route("/users/{id}", get(users_show));

let team_routes = Router::new()
    .route("/teams", get(teams_list));

// 合并成一个路由
let app = Router::new()
    .merge(user_routes)
    .merge(team_routes);

// 也可以写成 `user_routes.merge(team_routes)`

// 现在应用能接受：
// - GET /users
// - GET /users/{id}
// - GET /teams

async fn users_list() {}
async fn users_show() {}
async fn teams_list() {}
```

### 带状态的合并

与 `nest` 一样，被合并的两个路由器必须状态类型相同；不同时可以用 `with_state` 先统一：

```rust
use axum::{
    Router,
    routing::get,
    extract::State,
};

#[derive(Clone)]
struct InnerState {}

#[derive(Clone)]
struct OuterState {}

async fn inner_handler(state: State<InnerState>) {}

let inner_router = Router::new()
    .route("/bar", get(inner_handler))
    .with_state(InnerState {});

async fn outer_handler(state: State<OuterState>) {}

let app = Router::new()
    .route("/", get(outer_handler))
    .merge(inner_router)
    .with_state(OuterState {});
```

### 合并 fallback

合并时 fallback 也会合并，但**两个路由器中最多只能有一个带 fallback**。如果两个都有，`merge` 会 panic——因为 `Router` 只允许一个 fallback。

## 回退路由：fallback

`Router::fallback(handler)` 添加一个兜底处理器：当没有任何路由匹配请求时调用它。

```rust
use axum::{
    Router,
    routing::get,
    handler::Handler,
    response::IntoResponse,
    http::{StatusCode, Uri},
};

let app = Router::new()
    .route("/foo", get(|| async { /* ... */ }))
    .fallback(fallback);

async fn fallback(uri: Uri) -> (StatusCode, String) {
    (StatusCode::NOT_FOUND, format!("No route for {uri}"))
}
```

:::warn fallback 只在「完全没匹配到任何路由」时触发
- 如果请求匹配到了某个处理器，但处理器自己返回了 404，**不会**调用 fallback。
- 这条规则同样适用于 `MethodRouter`：路径匹配上了，但方法没有对应的处理器（例如只注册了 `get`，来了 `POST`），也不会调用 `Router` 的 fallback——这种情况该用 `MethodRouter::fallback`。
:::

### 没有任何其他路由时

如果应用不需要其他路由、只想让**所有请求**都交给同一个处理器，用 `Router::new().fallback(handler)` 并不是最优写法：

```rust
use axum::Router;

async fn handler() {}

let app = Router::new().fallback(handler);
```

更好的方式是直接把这个处理器当作服务运行——省掉了路由匹配的开销：

```rust
use axum::handler::HandlerWithoutStateExt;

async fn handler() {}

let listener = tokio::net::TcpListener::bind("0.0.0.0:3000").await.unwrap();
axum::serve(listener, handler.into_make_service()).await.unwrap();
```
