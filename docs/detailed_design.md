# Detailed Frontend UI/UX & Database Design (详细设计文档)
## 项目名称：ATE Lite (AiToEarn Lite)

---

## 1. 数据库设计 (Database Schema Design)

ATE Lite 采用本地 SQLite + 云端 PostgreSQL 双库设计，既保证了客户端数据的绝对隐私性，又实现了商业授权与管理后台的数据监控。

### 1.1 客户端本地存储 (Local SQLite Schema)

SQLite 用于存储用户私密的账户 Cookie 和稿件内容，这些数据不上传至 SaaS 云端。

```mermaid
erDiagram
    local_config {
        string key PK
        string value
        datetime updated_at
    }
    accounts {
        string id PK
        string platform_id
        string platform_name
        string account_name
        string avatar_url
        string encrypted_cookie
        integer status
        datetime expires_at
        datetime updated_at
    }
    drafts {
        string id PK
        string title
        string content
        string tags
        string media_files
        datetime created_at
        datetime updated_at
    }
    publish_tasks {
        string id PK
        string draft_id FK
        string account_id FK
        string status
        string publish_url
        string post_id
        string error_message
        datetime run_at
        datetime completed_at
    }
    drafts ||--o{ publish_tasks : "generates"
    accounts ||--o{ publish_tasks : "executes on"
```

#### DDL 定义：
```sql
-- 1. 账号表 (支持单平台绑定多个账号态)
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,                       -- UUID 或 平台标记+自增 (例如: "xhs_112233")
    platform_id TEXT NOT NULL,                 -- 平台标识: 'douyin', 'xhs', 'bilibili', 'weibo'
    platform_name TEXT NOT NULL,               -- 平台显示名称: '抖音', '小红书', '哔哩哔哩'
    account_name TEXT NOT NULL,                -- 账号昵称 (如: "科技博主A")
    avatar_url TEXT,                           -- 头像本地路径
    encrypted_cookie TEXT NOT NULL,            -- 设备密钥加密后的 Cookie (AES-GCM-256)
    status INTEGER DEFAULT 1,                  -- 状态: 1=在线, 0=离线/失效需重新扫码
    expires_at DATETIME,                       -- Cookie 预估过期时间
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_accounts_platform ON accounts(platform_id);

-- 2. 稿件草稿表 (去除了原先与特定平台绑定的 target_platforms 列，使任务分配完全解耦)
CREATE TABLE IF NOT EXISTS drafts (
    id TEXT PRIMARY KEY,                       -- UUID
    title TEXT DEFAULT '',                     -- 标题
    content TEXT DEFAULT '',                   -- 正文
    tags TEXT DEFAULT '[]',                    -- JSON 数组, 标签
    media_files TEXT DEFAULT '[]',             -- JSON 数组, 本地音视频或图片绝对路径
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 3. 发布任务表 (支持 1 个草稿生成多账号发布任务)
CREATE TABLE IF NOT EXISTS publish_tasks (
    id TEXT PRIMARY KEY,                       -- Task UUID
    draft_id TEXT NOT NULL,                    -- 关联草稿
    account_id TEXT NOT NULL,                  -- 关联具体绑定的社交账号 (多账号多任务)
    status TEXT NOT NULL,                      -- 状态: 'pending', 'running', 'success', 'failed'
    publish_url TEXT,                          -- 发布后的文章/视频线上链接
    post_id TEXT,                              -- 平台文章/视频唯一标识
    error_message TEXT,                        -- 执行报错详情
    run_at DATETIME,                           -- 实际执行开始时间
    completed_at DATETIME,                     -- 任务完成/失败时间
    FOREIGN KEY (draft_id) REFERENCES drafts(id) ON DELETE CASCADE,
    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
);
CREATE INDEX idx_tasks_status ON publish_tasks(status);
CREATE INDEX idx_tasks_draft ON publish_tasks(draft_id);

-- 4. 本地配置表
CREATE TABLE IF NOT EXISTS local_config (
    key TEXT PRIMARY KEY,                      -- 如 'jwt_token', 'license_key', 'license_cached_at', 'license_signature'
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

---

### 1.2 云端 SaaS 存储 (Cloud PostgreSQL Schema)

用于管理用户账号、Stripe 订阅、设备许可证以及由客户端回传的脱敏运行日志（供管理后台监测）。

```mermaid
erDiagram
    users {
        uuid id PK
        string email
        string password_hash
        boolean is_frozen
        timestamp created_at
    }
    subscriptions {
        uuid id PK
        uuid user_id FK
        string tier
        string status
        timestamp expires_at
    }
    licenses {
        uuid id PK
        uuid user_id FK
        string license_key
        string tier
        boolean is_active
        timestamp expires_at
    }
    devices {
        uuid id PK
        uuid license_id FK
        string fingerprint
        string os
        timestamp activated_at
    }
    telemetry_logs {
        uuid id PK
        uuid user_id FK
        string device_fingerprint
        string platform_id
        string status
        string error_code
        integer duration_ms
        timestamp created_at
    }
    users ||--o{ subscriptions : "buys"
    users ||--o{ licenses : "owns"
    licenses ||--o{ devices : "activates on"
    users ||--o{ telemetry_logs : "records"
```

#### DDL 定义：
```sql
-- 1. 用户基本账户表
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    is_frozen BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Stripe/支付订阅表
CREATE TABLE IF NOT EXISTS subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    tier VARCHAR(50) NOT NULL,                 -- 'free', 'pro', 'enterprise'
    status VARCHAR(50) NOT NULL,               -- 'active', 'past_due', 'canceled', 'expired'
    expires_at TIMESTAMP WITH TIME ZONE,
    stripe_subscription_id VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 3. 商业授权许可证表
CREATE TABLE IF NOT EXISTS licenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    license_key VARCHAR(255) UNIQUE NOT NULL,  -- 兑换 Key (AP-PRO-XXXXX)
    tier VARCHAR(50) NOT NULL,                 -- 'pro', 'enterprise'
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL
);
CREATE INDEX idx_licenses_key ON licenses(license_key);

-- 4. 激活设备表
CREATE TABLE IF NOT EXISTS devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    license_id UUID REFERENCES licenses(id) ON DELETE CASCADE,
    fingerprint VARCHAR(255) NOT NULL,          -- 客户端设备硬件指纹 (SHA-256)
    name VARCHAR(100),                          -- 设备别名 (如 "Tommy's MacBook Pro")
    os VARCHAR(50),                             -- 'macos', 'windows', 'linux'
    activated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(license_id, fingerprint)
);

-- 5. 脱敏运行与分析遥测表 (管理后台数据源)
CREATE TABLE IF NOT EXISTS telemetry_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL, -- 允许匿名/未关联
    device_fingerprint VARCHAR(255),
    platform_id VARCHAR(50) NOT NULL,          -- 'xhs', 'douyin', 'bilibili' 等
    status VARCHAR(20) NOT NULL,               -- 'success', 'failed'
    error_code VARCHAR(50),                    -- 错误码，如 'CDP_CONN_FAIL', 'SELECTOR_NOT_FOUND'
    error_message TEXT,                        -- 脱敏后的错误文本
    duration_ms INTEGER,                       -- 执行耗时
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_telemetry_time ON telemetry_logs(created_at);
CREATE INDEX idx_telemetry_platform ON telemetry_logs(platform_id);
```

---

## 2. 前端页面视觉与 UX 设计 (Frontend UI/UX Specification)

为了给创作者提供流畅的高级感体验，前端整体采用 **暗色调极简玻璃拟态（Glassmorphism Dark Mode）** 视觉风格，搭配和谐的渐变微动特效。

---

## 3. SaaS 管理后台设计 (Admin Portal Specification)

SaaS 管理后台是一个仅限管理员访问的 Web 控制台（集成于云端系统），用于监控平台的整体运营健康状况。

### 3.1 核心布局与看板视图 (Dashboard Layout)

SaaS 管理控制台包含四大核心分析视口。

```
+---------------------------------------------------------------------------------------------------+
|  ATE Lite 管理控制中心 (Admin Dashboard)                                          [当前管理员: Admin]  |
+---------------------------------------------------------------------------------------------------+
|  [ 指标看板 ]    [ 用户管理 ]    [ 授权监控 ]    [ RPA 脚本与异常排查 ]                               |
+---------------------------------------------------------------------------------------------------+
|  📊 运营数据一览 (KPI Metrics Overview)                                                            |
|  +--------------------+  +--------------------+  +--------------------+  +---------------------+  |
|  | 👥 今日活跃设备(DAU)|  | 📈 今日发布任务(PV) |  | 🟢 整体发布成功率   |  | 💰 本月预估营收(MRR)|  |
|  |      2,845 台      |  |      12,490 次     |  |       96.42%       |  |      $14,820 USD    |  |
|  |     [ +12% 环比 ]  |  |     [ +8% 环比 ]   |  |   [ 🔴 异常波动警告 ]|  |     [ +15% 环比 ]   |  |
|  +--------------------+  +--------------------+  +--------------------+  +---------------------+  |
|                                                                                                   |
|  🔔 RPA 运行监控与报错频次排行 (RPA Error Analyzer)                                                 |
|  +-------------------------------------------------+-------------------------------------------+  |
|  | 平台发布量及成功率 (Platform Share)              | 24小时高频报错排行 (Top Failures)         |  |
|  | - 小红书 (xhs):   6,432 次 (🟢 98.2%)           | 1. SelectorError (xhs_publish_btn) [342次]|  |
|  | - 抖音 (douyin):  3,110 次 (🟢 97.5%)           |    --> 平台界面疑似改版，需要紧急修复        |  |
|  | - 视频号 (wechat): 2,040 次 (🟡 91.1%)           | 2. ConnectionError (cdp_timeout)   [102次]|  |
|  | - 哔哩哔哩 (bili):   908 次 (🟢 99.1%)           | 3. AccountInvalid (cookie_expired) [85次] |  |
|  +-------------------------------------------------+-------------------------------------------+  |
|                                                                                                   |
|  🎟️ 用户反馈工单快速通道 (Recent Feedback Tickets)                                                  |
|  | - user1@test.com: 小红书图片上传失败... [Bug]    [状态: Open]    [📅 2小时前]    [ 查看详情 ]    |
|  | - user2@demo.com: 建议增加微信朋友圈分发... [Feat] [状态: Resolved] [📅 1天前]     [ 查看详情 ]    |
|  +---------------------------------------------------------------------------------------------+  |
+---------------------------------------------------------------------------------------------------+
```

---

### 3.2 管理后台核心 API 接口与 SQL 统计逻辑

#### 3.2.1 每日活跃设备 (DAU) 与发布量 (PV) 接口
* **Endpoint**：`GET /api/admin/metrics/daily`
* **SQL 逻辑**：
  ```sql
  -- 统计 DAU: 过去24小时内产生遥测日志的独立设备数
  SELECT COUNT(DISTINCT device_fingerprint) AS active_devices 
  FROM telemetry_logs 
  WHERE created_at >= NOW() - INTERVAL '1 day';
  
  -- 统计 PV: 过去24小时成功和失败的发布总量
  SELECT 
      COUNT(*) AS total_publishes,
      SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success_publishes,
      ROUND(100.0 * SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) / COUNT(*), 2) AS success_rate
  FROM telemetry_logs
  WHERE created_at >= NOW() - INTERVAL '1 day';
  ```

#### 3.2.2 高频发布报错分析接口 (用于 RPA 脚本维护预警)
* **Endpoint**：`GET /api/admin/metrics/errors`
* **说明**：此接口用于监控近 24 小时内的 RPA 失败原因。如果有某一个选择器错误（如：`xhs_publish_btn` 找不到）的频次突然异常飙升，表示小红书平台前端代码已更新，管理员需更新云端加密 Python 脚本，以实现对客户端的热修复。
* **SQL 逻辑**：
  ```sql
  SELECT 
      platform_id,
      error_code,
      COUNT(*) AS occur_count,
      MAX(error_message) AS sample_error_message,
      MAX(created_at) AS last_occurred_at
  FROM telemetry_logs
  WHERE status = 'failed' AND created_at >= NOW() - INTERVAL '1 day'
  GROUP BY platform_id, error_code
  ORDER BY occur_count DESC
  LIMIT 10;
  ```

#### 3.2.3 授权监控接口 (排查多开或滥用 Key)
* **Endpoint**：`GET /api/admin/licenses/abuse`
* **说明**：找出被过度激活的许可证（如 Pro 级 License 关联了异常多的物理指纹）。
* **SQL 逻辑**：
  ```sql
  SELECT 
      l.license_key,
      u.email AS user_email,
      l.tier,
      COUNT(d.id) AS activated_devices_count,
      l.expires_at
  FROM licenses l
  JOIN users u ON l.user_id = u.id
  LEFT JOIN devices d ON d.license_id = l.id
  GROUP BY l.id, l.license_key, u.email, l.tier, l.expires_at
  HAVING COUNT(d.id) > 3 AND l.tier = 'pro'  -- Pro 版超出 3 台属于异常激活
  ORDER BY activated_devices_count DESC;
  ```
