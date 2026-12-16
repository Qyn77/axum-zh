数据库连接池、配置、第三方服务客户端等状态，常常需要在多个处理器之间共享。axum 里最常见的做法有四种，**首选 `State` 提取器**。

## 四种方式一览

| 方式 | 类型安全 | 灵活性 | 主要缺点 |
|---|---|---|---|
| `State` 提取器 | 好（编译期检查） | 一般 | 需要 `with_state` 统一状态类型 |
| request extensions（`Extension`） | 弱（运行期查找） | 好 | 类型不存在时运行时报 500 |
| 闭包捕获 | 好 | 好 | 写法最啰嗦 |
| task-local 变量 | 弱 | 最好 | 依赖执行器支持；能共享到 `IntoResponse` |

## 用 `State` 提取器（推荐）

```rust
use axum::{
    extract::State,
    routing::get,
    Router,
};
use std::sync::Arc;

struct AppState {
    // 可以放配置、数据库连接池，或者任何需要共享的状态
}

let shared_state = Arc::new(AppState { /* ... */ });

let app = Router::new()
    .route("/", get(handler))
    .with_state(shared_state);

async fn handler(
    State(state): State<Arc<AppState>>,
) {
    // 使用 `state`……
}
```

:::note 为什么常用 `Arc`
状态在**每个请求**到来时都会被 `clone` 一次。把状态包进 `Arc` 能让克隆变得很便宜（只增加引用计数）。如果结构体的每个字段本身克隆就很便宜（比如每个字段都是 `Arc` 或 `Copy` 类型），也可以直接给结构体加 `#[derive(Clone)]`，不用 `Arc`。
:::

`State` 是一个提取器，所以和其他提取器一样：**必须放在消耗请求体的提取器之前**（见[提取器的顺序](extract.html#sec-4)）。

另外，`State` 是**全局的**——同一个路由器收到的每个请求看到的是同一份状态。如果你要访问的是“从请求派生出来的数据”（比如当前登录用户），应该用 `Extension` 而不是 `State`。

### 子状态与 `FromRef`

`State` 一次只能提取一种状态类型，但可以用 `FromRef` 提取「子状态」——让只关心一部分状态的处理器只拿到它需要的那一部分：

```rust
use axum::{Router, routing::get, extract::{State, FromRef}};

// 应用状态
#[derive(Clone)]
struct AppState {
    // 里面包含 API 专属的状态
    api_state: ApiState,
}

// API 专属状态
#[derive(Clone)]
struct ApiState {}

// 支持把 `&AppState` 转换成 `ApiState`
impl FromRef<AppState> for ApiState {
    fn from_ref(app_state: &AppState) -> ApiState {
        app_state.api_state.clone()
    }
}

let state = AppState {
    api_state: ApiState {},
};

let app = Router::new()
    .route("/", get(handler))
    .route("/api/users", get(api_users))
    .with_state(state);

async fn api_users(
    // 只拿 API 专属状态
    State(api_state): State<ApiState>,
) {
}

async fn handler(
    // 仍然可以拿到顶层状态
    State(state): State<AppState>,
) {
}
```

嫌手写麻烦时，可以开启 `macros` feature 后用 `#[derive(FromRef)]` 自动生成实现：

```rust
#[derive(Clone, axum::extract::FromRef)]
struct AppState {
    api_state: ApiState,
}
```

### `Router<S>` 类型参数是什么意思

你可能会在类型签名里看到 `Router<S>`。它的含义是：**这个路由器还缺一个类型为 `S` 的状态，才能处理请求**。

- `Router::new()` 默认返回 `Router<()>`；但一旦你用到了 `State<AppState>`，类型推断会把它变成 `Router<AppState>`。
- 调用 `.with_state(s)` 把状态 `s` 提供进去，通常会得到 `Router<()>`。
- **只有 `Router<()>` 才能传给 `axum::serve`**——不能带着“缺失的状态”去跑服务。

换句话说，`Router<S>` 里的类型参数不是“我拥有的状态”，而是“我**还缺**的状态”。这也是为什么在组合带不同状态的路由器时，需要先用 `with_state` 对齐类型（见[路由：带状态的嵌套](routing.html)）。

### 共享可变状态

状态本身是不可变地共享的；如果要修改，可以配合 `Arc<Mutex<_>>`、`Arc<RwLock<_>>` 或原子类型：

```rust
use axum::{Router, routing::get, extract::State};
use std::sync::{Arc, Mutex};

#[derive(Clone)]
struct AppState {
    data: Arc<Mutex<String>>,
}

async fn handler(State(state): State<AppState>) {
    {
        let mut data = state.data.lock().expect("mutex was poisoned");
        *data = "updated foo".to_owned();
    }

    // ...
}

let state = AppState {
    data: Arc::new(Mutex::new("foo".to_owned())),
};

let app = Router::new()
    .route("/", get(handler))
    .with_state(state);
```

:::warn 不要在持有 `std::sync::MutexGuard` 时跨 `.await`
`MutexGuard` 不是 `Send`，跨 `.await` 持有它会让处理器的 Future 变成 `!Send`，从而编译失败。缩小锁的作用域（像上面那样用 `{}` 包住），或者改用 `tokio::sync::Mutex`。
:::

### 给库作者：让提取器支持 `State`

如果你在写库，提取器需要访问调用方的状态，推荐这样写：保持 `S` 泛型，但要求 `S` 能提供你的库所需的状态类型，让用户去实现 `FromRef<UserState> for MyLibraryState`：

```rust
use axum_core::extract::{FromRequestParts, FromRef};
use http::request::Parts;
use std::convert::Infallible;

// 你的库提供的提取器
struct MyLibraryExtractor;

impl<S> FromRequestParts<S> for MyLibraryExtractor
where
    // 保持 `S` 泛型，但要求它能产生 `MyLibraryState`。
    // 这意味着用户需要实现 `FromRef<UserState> for MyLibraryState`
    MyLibraryState: FromRef<S>,
    S: Send + Sync,
{
    type Rejection = Infallible;

    async fn from_request_parts(parts: &mut Parts, state: &S) -> Result<Self, Self::Rejection> {
        // 从状态引用中拿到 `MyLibraryState`
        let state = MyLibraryState::from_ref(state);

        // ...
    }
}

// 你的库需要的状态
struct MyLibraryState {
    // ...
}
```

:::tip 依赖 `axum-core`
库作者实现 `FromRequest`、`FromRequestParts`、`IntoResponse` 时，请尽量依赖 `axum-core` 而不是 `axum`，它更不容易出现破坏性变更。
:::

## 用 request extensions

另一种方式是把状态作为 `Extension` 层加进去，再用 `Extension` 提取器取出来：

```rust
use axum::{
    extract::Extension,
    routing::get,
    Router,
};
use std::sync::Arc;

struct AppState {
    // ...
}

let shared_state = Arc::new(AppState { /* ... */ });

let app = Router::new()
    .route("/", get(handler))
    .layer(Extension(shared_state));

async fn handler(
    Extension(state): Extension<Arc<AppState>>,
) {
    // ...
}
```

**缺点**：如果提取错了类型，或者忘了加这一层，编译期不会报错，而是运行期返回 `500 Internal Server Error`。所以能用 `State` 时优先用 `State`。

## 用闭包捕获

也可以直接把状态捕获进处理器闭包：

```rust
use axum::{
    Json,
    extract::{Extension, Path},
    routing::{get, post},
    Router,
};
use std::sync::Arc;
use serde::Deserialize;

struct AppState {
    // ...
}

let shared_state = Arc::new(AppState { /* ... */ });

let app = Router::new()
    .route(
        "/users",
        post({
            let shared_state = Arc::clone(&shared_state);
            move |body| create_user(body, shared_state)
        }),
    )
    .route(
        "/users/{id}",
        get({
            let shared_state = Arc::clone(&shared_state);
            move |path| get_user(path, shared_state)
        }),
    );

async fn get_user(Path(user_id): Path<String>, state: Arc<AppState>) {
    // ...
}

async fn create_user(Json(payload): Json<CreateUserPayload>, state: Arc<AppState>) {
    // ...
}

#[derive(Deserialize)]
struct CreateUserPayload {
    // ...
}
```

**缺点**：这是最啰嗦的一种写法。不过它类型安全，而且不需要 `with_state`。

## 用 task-local 变量

task-local 变量同样可以共享状态，而且它还能在 `IntoResponse` 实现里访问到（前面三种方式做不到）：

```rust
use axum::{
    extract::Request,
    http::{header, StatusCode},
    middleware::{self, Next},
    response::{IntoResponse, Response},
    routing::get,
    Router,
};
use tokio::task_local;

#[derive(Clone)]
struct CurrentUser {
    name: String,
}
task_local! {
    pub static USER: CurrentUser;
}

async fn auth(req: Request, next: Next) -> Result<Response, StatusCode> {
    let auth_header = req
        .headers()
        .get(header::AUTHORIZATION)
        .and_then(|header| header.to_str().ok())
        .ok_or(StatusCode::UNAUTHORIZED)?;
    if let Some(current_user) = authorize_current_user(auth_header).await {
        // 状态在这里（中间件里）设置
        Ok(USER.scope(current_user, next.run(req)).await)
    } else {
        Err(StatusCode::UNAUTHORIZED)
    }
}

async fn authorize_current_user(auth_token: &str) -> Option<CurrentUser> {
    Some(CurrentUser {
        name: auth_token.to_string(),
    })
}

struct UserResponse;

impl IntoResponse for UserResponse {
    fn into_response(self) -> Response {
        // 在 `IntoResponse` 实现里访问状态
        let current_user = USER.with(|u| u.clone());
        (StatusCode::OK, current_user.name).into_response()
    }
}

async fn handler() -> UserResponse {
    UserResponse
}

let app: Router = Router::new()
    .route("/", get(handler))
    .route_layer(middleware::from_fn(auth));
```

**缺点**：只适用于支持 task-local 变量的异步执行器。上面用的是 tokio 的 `task_local!` 宏；smol 目前还没有等价功能。此外它是运行期查找，类型安全不如 `State`。

## 在中间件里访问状态

- 用 `middleware::from_fn_with_state(state, f)` 给 `from_fn` 中间件传状态，最后记得 `.with_state(state)`。
- 自定义 `tower::Layer` 时，把状态字段放进 `Layer` 和它产生的 `Service` 里。
- 中间件想把数据交给处理器（如当前用户），用 request extensions：`req.extensions_mut().insert(...)` 配合处理器的 `Extension<T>` 提取器。

完整代码示例见[中间件：在中间件中访问状态](middleware.html)。
