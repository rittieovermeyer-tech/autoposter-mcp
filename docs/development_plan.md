# Development Plan & Subagent Task Breakdown (开发计划与任务拆分)
## 项目名称：ATE Lite (AiToEarn Lite)

---

## 1. 研发阶段划分 (Phases of Development)

项目整体研发计划分为 7 个阶段，按技术依赖顺序递进。

```
 ┌──────────────────────┐
 │   Phase 1: 环境打底  │ (Tauri 2.0 Rust 壳 + 绿色 Python 侧车 + SQLite 架构初始化)
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐
 │  Phase 2: 浏览器控制 │ (CDP 远程调试开启 + Python Playwright 自动化 Cookie 获取)
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐
 │  Phase 3: 本地编辑器 │ (草稿箱设计 + 渐进式延迟登录弹窗 + 多账号关联表关联)
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐
 │   Phase 4: 执行引擎  │ (云端解密 + 管道 Stdcode 灌入内存 + 串行队列抖动调度)
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐
 │  Phase 5: MCP 与接入 │ (Axum 本地 SSE 端点暴露 + Cursor 智能体联调对接)
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐
 │   Phase 6: SaaS 授权 │ (云端 PostgreSQL + License 激活验证 API + 3天离线验签机制)
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐
 │   Phase 7: 管理后台  │ (脱敏遥测打点 + Admin Dashboard 看板界面开发)
 └──────────────────────┘
```

---

## 2. Agent 任务详细拆分 (Subagent Task Breakdown)

### 阶段 1：环境打底与侧车装配 (Phase 1)
* **任务 1.1: 初始化 Tauri 2.0 应用项目**
  * **目标**：在 `/Users/tommy/.gemini/antigravity/scratch/ate-lite` 初始化 Tauri 项目，前端使用 React + TypeScript + Vanilla CSS（毛玻璃暗黑视觉设计）。
  * **输出**：项目主框架及 `tauri.conf.json` 配置。
* **任务 1.2: 精简 Python 运行环境及侧车配置**
  * **目标**：下载并配置 `python-build-standalone` 侧车，包含 Playwright 库，确保无需安装依赖即可运行。
  * **输出**：可以在 Rust 端拉起的绿色版 Python Sidecar。
* **任务 1.3: SQLite 数据库建立与硬件密钥对接**
  * **目标**：使用 `sqlx` 初始化 SQLite。使用系统 Keyring（Keychain/Credentials Manager）派生出加密 Key，编写 `accounts` 数据的加密读写。
  * **输出**：SQLite 数据库及 AES-GCM 封装模块。

### 阶段 2：浏览器 CDP 控制与 Cookie 提取 (Phase 2)
* **任务 2.1: 系统 Chrome 进程唤起与接管**
  * **目标**：Rust 模块用于检测系统已装 Chrome 并以 `--remote-debugging-port=9222` 参数启动。
  * **输出**：浏览器启动管理器。
* **任务 2.2: 编写 Python CDP 脚本提取 Cookie**
  * **目标**：在 Python 侧车中编写抓取脚本，连接 `127.0.0.1:9222` 并按目标域名提取 Cookie 序列化输出。
  * **输出**：Cookie 提取 Python RPA 脚本。

### 阶段 3：本地草稿箱、多账号选择与登录拦截 (Phase 3)
* **任务 3.1: 编辑器与多账号选择 UI**
  * **目标**：前端 React 实现写稿（上传本地视频、图片、标签），支持下拉复选框多选已绑定的社交账号，支持保存为草稿。
  * **输出**：多选发布编辑器组件。
* **任务 3.2: 延迟登录拦截与任务暂存**
  * **目标**：用户点击“一键发布”时校验本地 Token。未登录则在后台将表单数据转入本地 SQLite `drafts` 表，生成 `pending_login` 草稿，并弹出模态框拦截。
  * **输出**：拦截中间件 + 登录模态框。
* **任务 3.3: 自动登录唤醒**
  * **目标**：登录成功并获得 JWT Token 后，自动调取 `pending_login` 任务记录并恢复发布任务的下发。
  * **输出**：任务唤醒模块。

### 阶段 4：Stdin 执行引擎与多账号串行队列 (Phase 4)
* **任务 4.1: 云端脚本 AES 解密与内存注入**
  * **目标**：客户端通过 JWT 请求云端加密的 RPA 脚本。Rust 端使用 AES 内存解密，获得 Python 代码。通过管道 Stdin 注入 Python Sidecar 执行。
  * **输出**：解密模块 + 管道注入管理器。
* **任务 4.2: 串行队列抖动调度器**
  * **目标**：在 Rust 调度层，接收多账号发布指令，为每个账号生成单独任务，以串行队列（Serial Queue）执行，且在任务间执行 `60s ~ 180s` 的随机延时（Jitter Delay）。
  * **输出**：带随机抖动延时的串行任务调度器。

### 阶段 5：本地 MCP Server 服务化 (Phase 5)
* **任务 5.1: 集成 Axum HTTP SSE Server**
  * **目标**：在 Rust 中集成 Axum，仅监听 `127.0.0.1:3015`，实现 MCP 标准的 `/mcp/sse` 连接和 `/mcp/message` 消息通道。
  * **输出**：SSE 本地服务端。
* **任务 5.2: 暴露 MCP 工具集**
  * **目标**：暴露 `list_linked_accounts`、`publish_content`（支持多账号关联）以及 `get_system_status`。
  * **输出**：MCP Tool 调用接口，Cursor/Claude 智能体成功对接。

### 阶段 6：云端 SaaS 授权与离线签名校验 (Phase 6)
* **任务 6.1: SaaS 许可证数据库与激活 API**
  * **目标**：在 Express 云端后台部署 PostgreSQL 表结构（`users`、`subscriptions`、`licenses`、`devices`）。编写 `/api/license/activate` 和 `/api/license/verify` 接口，支持设备硬件指纹绑定（最多 3 台）。
  * **输出**：SaaS 授权 API 路由。
* **任务 6.2: 客户端 3 天离线 HMAC 验签**
  * **目标**：SaaS 接口返回包含过期时间及硬件指纹的 HMAC 签名。客户端在本地 SQLite `local_config` 中缓存。Rust 端实现离线时自动验签，允许 3 天离线宽限，超时回退为免费版。
  * **输出**：客户端离线容灾鉴权逻辑。

### 阶段 7：SaaS 管理后台与数据遥测监测 (Phase 7)
* **任务 7.1: 客户端脱敏遥测打点**
  * **目标**：客户端在发布任务完成后（无论成功/失败），将脱敏信息（平台ID、耗时、状态、脱敏后的错误码与错误信息）通过 `/api/v1/telemetry` 上报给 SaaS 后台。
  * **输出**：客户端遙测上报模块。
* **任务 7.2: 管理后台 Metrics API 及可视画板 (Admin View)**
  * **目标**：编写云端管理员端点（`/api/admin/metrics`），聚合统计 PV、活跃设备数、平台成功率排行与异常错误报警。在前端开发管理后台大屏看板。
  * **输出**：管理后台接口 + 玻璃拟态管理后台大屏。
