# Technical Architecture Design (技术架构设计文档)
## 项目名称：ATE Lite (AiToEarn Lite)

---

## 1. 系统组件设计 (System Components)

ATE Lite 采用三层解耦的本地化架构，以实现“极度轻量”和“无环境依赖”。

```
┌────────────────────────────────────────────────────────────────────────┐
│                              Tauri Shell                               │
│                                                                        │
│   ┌───────────────────────────┐             ┌──────────────────────┐   │
│   │   Frontend (Webview)      │───IPC──────▶│     Rust Backend     │   │
│   │   React + TypeScript      │◀──Events────│     (Tauri Core)     │   │
│   └───────────────────────────┘             └──────────┬───────────┘   │
│                                                        │               │
│                                                   Spawn / Pipe         │
│                                                        │               │
│   ┌────────────────────────────────────────┐           │               │
│   │             Python Sidecar             │◀──────────┘               │
│   │  (python-build-standalone + Playwright)│                           │
│   └───────────────────┬────────────────────┘                           │
└───────────────────────┼────────────────────────────────────────────────┘
                        │ (CDP over WS)
                        ▼
            ┌───────────────────────┐
            │  Local Google Chrome  │
            │      (Port 9222)      │
            └───────────────────────┘
```

### 1.1 前端 (Frontend WebView)
* **技术选型**：Vite + React + TypeScript + Vanilla CSS。
* **职责**：
  * 提供自媒体账号管理界面、内容编辑器（支持标题、正文、标签、拖拽上传媒体文件）。
  * 支持多账号勾选、本地草稿箱视图。
  * 延迟登录弹窗拦截组件、SaaS 许可证输入与激活页面。

### 1.2 核心后端 (Tauri Rust Backend)
* **技术选型**：Rust (Tauri 2.0) + SQLite (sqlx) + Axum (MCP SSE Server)。
* **职责**：
  * **进程管理**：唤起和关闭本地 Chrome（开启调试端口），调用及销毁 Python 侧车进程。
  * **管道通信**：创建标准输入输出流管道，将内存中的代码灌入 Python。
  * **本地存储与加密**：读写 SQLite，集成 OS 级 Keyring 对 Cookie 进行 AES-GCM-256 加密。
  * **MCP SSE Server**：在后台运行并监听本地 `127.0.0.1:3015`，允许 AI Agent 交互。
  * **授权控制与队列调度**：校验用户 License Tier，调度多账号串行发布任务。

### 1.3 自动化执行器 (Python Playwright Sidecar)
* **技术选型**：精简版免安装 Python 环境 (python-build-standalone)。
* **依赖库**：`playwright`、`pycryptodome`、`httpx`。
* **职责**：
  * 作为一个“只读运行器”（Sidecar binary）。
  * 启动后通过 stdin 读取 Python 自动化发布源码并直接通过 `exec()` 在内存中运行。
  * 通过 Chrome DevTools Protocol 连接本地 Chrome 执行具体发布动作。

---

## 2. 通信协议与数据流 (IPC & Data Flow)

### 2.1 Tauri 命令通信 (Frontend ◄► Rust Backend)
前端通过 Tauri 的 `invoke` 通道向 Rust 发送指令，例如：
* `invoke("save_draft", { draft })`
* `invoke("start_chrome_debug")`
* `invoke("trigger_publish", { draft_id, account_ids })`
* `invoke("activate_license", { license_key })`

### 2.2 管道通信 (Rust Backend ◄► Python Sidecar)
Rust 启动 Python 侧车时设置：
```rust
.stdin(Stdio::piped())
.stdout(Stdio::piped())
.stderr(Stdio::piped())
```
* **输入 (Stdin)**：Rust 写入一段引导代码：
  ```python
  import sys, json
  # 读取第一行作为发布元数据 (JSON)
  meta = json.loads(sys.stdin.readline())
  # 读取后续所有行作为要执行的核心逻辑
  code = sys.stdin.read()
  exec(code, {'task': meta})
  ```
* **输出 (Stdout)**：Python 侧车在运行中，通过 `print(json.dumps({...}))` 实时输出 JSON 格式的执行日志，例如：
  `{"status": "uploading", "percent": 45}`
  Rust 实时解析并转换为 Tauri Event 推送给前端。

### 2.3 调试通信 (Python Sidecar ◄► Local Chrome)
使用 WebSocket 连接 Chrome 调试端口：
`ws://127.0.0.1:9222/devtools/browser/...`
Playwright 内部自动接管该连接，Python 通过 CDP 协议操控浏览器，不创建新的 Chromium 进程，因此无需安装额外的 Playwright 驱动。

---

## 3. 授权与多账号调度机制 (License & Multi-Account Scheduler)

### 3.1 许可证验证握手流程
当客户端启动或执行发布时，与云端进行双向鉴权：

```
┌──────────────┐                       ┌─────────────┐
│  Tauri Client│                       │  SaaS Cloud │
└──────┬───────┘                       └──────┬──────┘
       │                                      │
       │─── 1. POST /api/license/verify ─────>│
       │    (JWT + Device Fingerprint)        │
       │                                      │
       │<── 2. Return Verification Result ────│
       │    (Signed License HMAC + Tier Info) │
       │                                      │
       │─── 3. Cache Signed HMAC local ──────>│
       │    (Enables 3-day offline mode)      │
```

* **硬件指纹算法 (Device Fingerprint)**：
  Rust 后端采集系统主板 UUID (`sysinfo` 库)、MAC 地址、CPU 核心 ID，进行 SHA-256 哈希，生成机器唯一指纹 `device_uuid`。激活 License 时将其注册到 SaaS，Pro 级别最多允许绑定 3 个不同的 `device_uuid`。
* **离线机制校验**：
  本地 SQLite 存储：`license_cached_at` 和 `license_signature`。
  `license_signature` 是由 SaaS 用私钥生成的 HMAC，内容包含 `device_uuid + tier + expires_at + cached_at`。本地 Rust 离线时使用公钥或共享 Secret 进行签名合法性验证，若超过 3 天未与云端通信，或签名不合法，自动回退到 Free 限制。

### 3.2 脚本安全性与防护
* **阅后即焚**：解密出的自动化明文 Python 源码**绝对不以文件形式存入物理磁盘**，完全存储在 Rust 的 `String` 变量中，执行时流式灌入管道，子进程结束时自动释放内存。
* **SaaS 鉴权拦截**：用户本地即使拥有绑定的 Cookie，如果在云端订阅过期或未登录，云端也会拒绝下发对应的解密脚本，从而保护核心商业逻辑。

### 3.3 多账号发布顺序队列调度
当用户选择多个账号发布同一草稿时，调度流程如下：

```
[Draft Publish Triggered] (accounts: [Acct_A, Acct_B])
          │
          ▼
[Generate Task List in SQLite]
- Task 1: Acct_A (status: 'pending')
- Task 2: Acct_B (status: 'pending')
          │
          ▼
[Fetch Task 1] ──> Run RPA (Acct_A) ──> [Success / Failed]
          │
          ▼
[Task 1 Completed]
          │
          ▼
[Scheduler: Apply Random Jitter Delay (60s - 180s)]
          │
          ▼
[Fetch Task 2] ──> Run RPA (Acct_B) ──> [Success / Failed]
          │
          ▼
[All Tasks Finished]
```

* **安全随机时延 (Jitter Delay)**：
  防止同平台多账号在同一时刻执行发布而被系统风控，任务间会插入随机的 `Duration::from_secs(random_jitter)` (60-180s)，在延迟期间，后台向前端及 MCP 报告 `waiting_jitter` 状态。

---

## 4. 本地 MCP 服务设计 (Local MCP Server)

在 Rust 后端使用 `Axum` 启动一个 HTTP 服务器：
* **运行地址**：`http://127.0.0.1:3015/mcp`
* **通信形式**：支持 SSE (Server-Sent Events) 传输协议，接收 `POST /mcp/message` JSON-RPC 2.0 请求。
* **鉴权方式**：仅监听 `127.0.0.1` 环回接口，拒绝任何外部网络连接。

---

## 5. 遗留代码迁移评估 (Legacy Code Migration Assessment)

针对原有 Node.js 项目 (`autoposter-mcp`) 的模块，进行如下重构与重写划分：

| 遗留模块名称 | 编程语言 | 迁移策略 | 具体改造细则 |
| :--- | :--- | :--- | :--- |
| **`src/index.js`** (MCP 入口) | Node.js | **重写 (Rewrite)** | 使用 **Rust (Axum + SSE)** 重写。不再使用 Stdio 作为 StdioServerTransport，而是通过 Axum 暴露 loopback SSE 服务。工具响应函数改为读写本地 SQLite 并调度 Python Sidecar 任务。 |
| **`src/core/browser-engine.js`** | Node.js | **重构 (Port)** | 浏览器启动逻辑（以端口 9222 启动 Chrome 命令）转由 **Rust** 实现。Python 侧车脚本中仅保留通过 `connect_over_cdp` websocket 连接现有调试端口的逻辑。 |
| **`src/core/license-manager.js`** | Node.js | **重写 (Rewrite)** | 移植到 **Rust**。结合 `keyring` (保存主密钥) 和本地 SQLite 表进行到期校验，并实现 AES-GCM-256 本地解密 Cookie 数据。新增离线 HMAC 双向验签。 |
| **`src/platforms/*`** (RPA 脚本) | JS/Playwright | **重写 (Translate)** | 将各平台（xiaohongshu, zhihu, bilibili, weibo 等）的发布步骤**由 JS 翻译为 Python**。由于 Playwright 在 JS 和 Python 中的 API 映射几乎一致（例如 `page.locator()`、`page.mouse.click()`），因此可以完全保留现有的页面元素选择器和点击坐标（如小红书的 (415, 97) 和发布键坐标 (750, 855) ）。 |
| **`src/tools/generate.js`** | Node.js | **移植 (Port)** | 内容生成的 Prompt 工程和文本精简逻辑，可以作为 Tauri 内部 Rust 调用 OpenAI/Gemini API 的命令，也可以作为 SaaS 云端接口代为请求，以隐藏 API Key。 |
| **`src/core/plugin-registry.js`** | Node.js | **废弃 (Deprecate)** | 本地不再注册静态脚本。改由 Rust 在运行时根据任务的 `platform_id` 动态从云端 SaaS 接口下载解密的 Python 代码。 |
