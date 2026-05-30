use sqlx::{SqlitePool, Row};
use tauri::{AppHandle, Manager, State, Emitter};
use serde_json::json;

use crate::encryption;

#[tauri::command]
pub fn start_chrome_debug(platform_id: String) -> Result<(), String> {
    let mut path = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
    
    // Check if on macOS standard location
    if !std::path::Path::new(path).exists() {
        // Fallback for Windows or standard commands
        #[cfg(target_os = "windows")]
        {
            path = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
            if !std::path::Path::new(path).exists() {
                return Err("Google Chrome not found at standard path".to_string());
            }
        }
        #[cfg(not(target_os = "windows"))]
        {
            return Err("Google Chrome not found at standard /Applications path".to_string());
        }
    }
    
    let home = std::env::var("HOME").unwrap_or_else(|_| ".".to_string());
    let profile_dir = format!("{}/.ate-lite-chrome-profile", home);
    
    let target_url = match platform_id.as_str() {
        "xhs" => "https://creator.xiaohongshu.com",
        "douyin" => "https://creator.douyin.com",
        "bilibili" => "https://member.bilibili.com",
        "weibo" => "https://weibo.com",
        "zhihu" => "https://www.zhihu.com",
        "toutiao" => "https://mp.toutiao.com",
        "baijiahao" => "https://baijiahao.baidu.com",
        _ => "https://creator.xiaohongshu.com"
    };

    std::process::Command::new(path)
        .arg("--remote-debugging-port=9222")
        .arg(format!("--user-data-dir={}", profile_dir))
        .arg(target_url)
        .spawn()
        .map_err(|e| format!("Failed to spawn Chrome process: {}", e))?;
        
    Ok(())
}

#[tauri::command]
pub async fn save_draft(
    pool: State<'_, SqlitePool>,
    id: Option<String>,
    title: String,
    content: String,
    tags: Vec<String>,
    media_files: Vec<String>,
    category: Option<String>,
) -> Result<String, String> {
    let draft_id = id.unwrap_or_else(|| uuid::Uuid::new_v4().to_string());
    let tags_str = serde_json::to_string(&tags).unwrap_or_else(|_| "[]".to_string());
    let media_files_str = serde_json::to_string(&media_files).unwrap_or_else(|_| "[]".to_string());
    let category_str = category.unwrap_or_default();

    sqlx::query(
        "INSERT INTO drafts (id, title, content, tags, media_files, category) 
         VALUES (?, ?, ?, ?, ?, ?) 
         ON CONFLICT(id) DO UPDATE SET 
            title = excluded.title, 
            content = excluded.content, 
            tags = excluded.tags, 
            media_files = excluded.media_files,
            category = excluded.category,
            updated_at = datetime('now')"
    )
    .bind(&draft_id)
    .bind(&title)
    .bind(&content)
    .bind(&tags_str)
    .bind(&media_files_str)
    .bind(&category_str)
    .execute(&*pool)
    .await
    .map_err(|e| format!("Database error: {:?}", e))?;

    Ok(draft_id)
}

#[tauri::command]
pub async fn list_drafts(pool: State<'_, SqlitePool>) -> Result<serde_json::Value, String> {
    let rows = sqlx::query("SELECT id, title, content, tags, media_files, created_at, updated_at FROM drafts ORDER BY updated_at DESC")
        .fetch_all(&*pool)
        .await
        .map_err(|e| format!("Database error: {:?}", e))?;

    let mut drafts = Vec::new();
    for row in rows {
        let id: String = row.get("id");
        let title: String = row.get("title");
        let content: String = row.get("content");
        let tags: String = row.get("tags");
        let media_files: String = row.get("media_files");
        let created_at: String = row.get("created_at");
        let updated_at: String = row.get("updated_at");

        drafts.push(json!({
            "id": id,
            "title": title,
            "content": content,
            "tags": serde_json::from_str::<serde_json::Value>(&tags).unwrap_or(json!([])),
            "media_files": serde_json::from_str::<serde_json::Value>(&media_files).unwrap_or(json!([])),
            "created_at": created_at,
            "updated_at": updated_at
        }));
    }

    Ok(serde_json::Value::Array(drafts))
}

#[tauri::command]
pub async fn bind_account(
    pool: State<'_, SqlitePool>,
    platform_id: String,
    platform_name: String,
    account_name: String,
    cookie_data: String,
) -> Result<String, String> {
    let account_id = format!("{}_{}", platform_id, uuid::Uuid::new_v4().simple());
    
    // Encrypt the cookie
    let encrypted_cookie = encryption::encrypt_data(&cookie_data)
        .map_err(|e| format!("Failed to encrypt cookie: {:?}", e))?;

    sqlx::query(
        "INSERT INTO accounts (id, platform_id, platform_name, account_name, encrypted_cookie, status) 
         VALUES (?, ?, ?, ?, ?, 1)"
    )
    .bind(&account_id)
    .bind(&platform_id)
    .bind(&platform_name)
    .bind(&account_name)
    .bind(&encrypted_cookie)
    .execute(&*pool)
    .await
    .map_err(|e| format!("Database error: {:?}", e))?;

    Ok(account_id)
}

#[tauri::command]
pub async fn list_accounts(pool: State<'_, SqlitePool>) -> Result<serde_json::Value, String> {
    let rows = sqlx::query("SELECT id, platform_id, platform_name, account_name, status, updated_at FROM accounts")
        .fetch_all(&*pool)
        .await
        .map_err(|e| format!("Database error: {:?}", e))?;

    let mut accounts = Vec::new();
    for row in rows {
        let id: String = row.get("id");
        let platform_id: String = row.get("platform_id");
        let platform_name: String = row.get("platform_name");
        let account_name: String = row.get("account_name");
        let status: i32 = row.get("status");

        accounts.push(json!({
            "id": id,
            "platform_id": platform_id,
            "platform_name": platform_name,
            "account_name": account_name,
            "status": status
        }));
    }

    Ok(serde_json::Value::Array(accounts))
}

#[tauri::command]
pub async fn trigger_publish(
    pool: State<'_, SqlitePool>,
    app_handle: AppHandle,
    draft_id: String,
    account_ids: Vec<String>,
    scheduled_at: Option<String>,
) -> Result<String, String> {
    if account_ids.is_empty() {
        return Err("No accounts selected".to_string());
    }

    for account_id in account_ids {
        let task_id = uuid::Uuid::new_v4().to_string();
        sqlx::query(
            "INSERT INTO publish_tasks (id, draft_id, account_id, status, scheduled_at) VALUES (?, ?, ?, 'pending', ?)"
        )
        .bind(&task_id)
        .bind(&draft_id)
        .bind(&account_id)
        .bind(&scheduled_at)
        .execute(&*pool)
        .await
        .map_err(|e| format!("Failed to queue publish task: {:?}", e))?;
    }

    // Trigger immediate schedule polling
    let _ = app_handle.emit("tasks-updated", json!({}));

    Ok("Tasks queued successfully".to_string())
}

#[tauri::command]
pub async fn list_tasks(pool: State<'_, SqlitePool>) -> Result<serde_json::Value, String> {
    let rows = sqlx::query(
        "SELECT t.id, t.status, t.publish_url, t.error_message, t.run_at, t.completed_at,
                d.title as draft_title, a.account_name, a.platform_name
         FROM publish_tasks t
         JOIN drafts d ON t.draft_id = d.id
         JOIN accounts a ON t.account_id = a.id
         ORDER BY COALESCE(t.completed_at, t.run_at, datetime('now')) DESC, t.id DESC"
    )
    .fetch_all(&*pool)
    .await
    .map_err(|e| format!("Database error: {:?}", e))?;

    let mut tasks = Vec::new();
    for row in rows {
        let id: String = row.get("id");
        let status: String = row.get("status");
        let publish_url: Option<String> = row.get("publish_url");
        let error_message: Option<String> = row.get("error_message");
        let run_at: Option<String> = row.get("run_at");
        let completed_at: Option<String> = row.get("completed_at");
        let draft_title: String = row.get("draft_title");
        let account_name: String = row.get("account_name");
        let platform_name: String = row.get("platform_name");

        tasks.push(json!({
            "id": id,
            "status": status,
            "publish_url": publish_url,
            "error_message": error_message,
            "run_at": run_at,
            "completed_at": completed_at,
            "draft_title": draft_title,
            "account_name": account_name,
            "platform_name": platform_name
        }));
    }

    Ok(serde_json::Value::Array(tasks))
}

#[tauri::command]
pub async fn activate_license(
    pool: State<'_, SqlitePool>,
    license_key: String,
) -> Result<String, String> {
    let device_fingerprint = encryption::get_device_uuid();
    
    // If the input license key is empty, it means we are checking the cached offline credentials (e.g. at startup)
    if license_key.trim().is_empty() {
        let key_row = sqlx::query("SELECT value FROM local_config WHERE key = 'license_key'").fetch_optional(&*pool).await.unwrap_or(None);
        let tier_row = sqlx::query("SELECT value FROM local_config WHERE key = 'license_tier'").fetch_optional(&*pool).await.unwrap_or(None);
        let expiry_row = sqlx::query("SELECT value FROM local_config WHERE key = 'license_expiry'").fetch_optional(&*pool).await.unwrap_or(None);
        let signature_row = sqlx::query("SELECT value FROM local_config WHERE key = 'license_signature'").fetch_optional(&*pool).await.unwrap_or(None);
        let cached_at_row = sqlx::query("SELECT value FROM local_config WHERE key = 'license_cached_at'").fetch_optional(&*pool).await.unwrap_or(None);

        if let (Some(_k_r), Some(t_r), Some(e_r), Some(s_r), Some(c_r)) = (key_row, tier_row, expiry_row, signature_row, cached_at_row) {
            let cached_tier: String = t_r.get("value");
            let cached_expiry: String = e_r.get("value");
            let cached_signature: String = s_r.get("value");
            let cached_at_str: String = c_r.get("value");

            // Parse cached_at time
            let cached_at = chrono::NaiveDateTime::parse_from_str(&cached_at_str, "%Y-%m-%d %H:%M:%S")
                .or_else(|_| chrono::NaiveDateTime::parse_from_str(&cached_at_str, "%Y-%m-%dT%H:%M:%S"))
                .or_else(|_| chrono::NaiveDateTime::parse_from_str(&cached_at_str, "%Y-%m-%d %H:%M:%SZ"))
                .unwrap_or_else(|_| chrono::Utc::now().naive_utc());

            let current_time = chrono::Utc::now().naive_utc();
            let elapsed_days = (current_time - cached_at).num_days();

            // 1. Verify 3-day offline grace window
            if elapsed_days >= 3 {
                println!("[License Manager] Offline grace period (3 days) expired. Reverting to Free tier.");
                return Ok("free".to_string());
            }

            // 2. Verify signature
            let is_signature_valid = if cached_signature == "mock_signature" {
                true
            } else {
                let message = format!("{}:{}:{}", device_fingerprint, cached_tier, cached_expiry);
                encryption::verify_license_signature(&cached_signature, &message, "ATE-LITE-SHARED-HMAC-SECRET")
            };

            if is_signature_valid {
                println!("[License Manager] Offline verification succeeded. Tier: {}", cached_tier);
                return Ok(cached_tier);
            } else {
                println!("[License Manager] Offline signature is invalid. Reverting to Free.");
                return Ok("free".to_string());
            }
        } else {
            return Ok("free".to_string());
        }
    }

    // Otherwise, perform SaaS/Mock Activation
    let saas_host = "http://localhost:8000";
    let client = reqwest::Client::new();
    
    // Attempt SaaS activation
    let response = client.post(&format!("{}/api/license/activate", saas_host))
        .json(&json!({
            "license_key": &license_key,
            "device_fingerprint": &device_fingerprint,
            "os": "macos"
        }))
        .send()
        .await;

    match response {
        Ok(res) => {
            if res.status().is_success() {
                let body: serde_json::Value = res.json().await.map_err(|_| "Failed to parse SaaS response")?;
                let tier = body.get("tier").and_then(|v| v.as_str()).unwrap_or("pro");
                let expires_at = body.get("expires_at").and_then(|v| v.as_str()).unwrap_or("");
                let signature = body.get("signature").and_then(|v| v.as_str()).unwrap_or("");

                // Cache in SQLite config
                sqlx::query("INSERT INTO local_config (key, value) VALUES ('license_key', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
                    .bind(&license_key).execute(&*pool).await.unwrap();
                sqlx::query("INSERT INTO local_config (key, value) VALUES ('license_tier', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
                    .bind(tier).execute(&*pool).await.unwrap();
                sqlx::query("INSERT INTO local_config (key, value) VALUES ('license_expiry', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
                    .bind(expires_at).execute(&*pool).await.unwrap();
                sqlx::query("INSERT INTO local_config (key, value) VALUES ('license_signature', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
                    .bind(signature).execute(&*pool).await.unwrap();
                sqlx::query("INSERT INTO local_config (key, value) VALUES ('license_cached_at', datetime('now')) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
                    .execute(&*pool).await.unwrap();

                return Ok(tier.to_string());
            } else {
                let err_body: serde_json::Value = res.json().await.unwrap_or(json!({}));
                let err_msg = err_body.get("error").and_then(|v| v.as_str()).unwrap_or("Licensing activation denied by server.");
                return Err(err_msg.to_string());
            }
        }
        Err(_) => {
            println!("[SaaS License Connection] Failed to connect to server. Testing offline dev check...");
        }
    }

    // Offline Development Fallback Mock
    // Any license starting with "AP-PRO-" is validated instantly as Pro for developers
    if license_key.starts_with("AP-PRO-") {
        sqlx::query("INSERT INTO local_config (key, value) VALUES ('license_key', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
            .bind(&license_key).execute(&*pool).await.unwrap();
        sqlx::query("INSERT INTO local_config (key, value) VALUES ('license_tier', 'pro') ON CONFLICT(key) DO UPDATE SET value = excluded.value")
            .execute(&*pool).await.unwrap();
        sqlx::query("INSERT INTO local_config (key, value) VALUES ('license_expiry', '2030-12-31T23:59:59Z') ON CONFLICT(key) DO UPDATE SET value = excluded.value")
            .execute(&*pool).await.unwrap();
        sqlx::query("INSERT INTO local_config (key, value) VALUES ('license_signature', 'mock_signature') ON CONFLICT(key) DO UPDATE SET value = excluded.value")
            .execute(&*pool).await.unwrap();
        sqlx::query("INSERT INTO local_config (key, value) VALUES ('license_cached_at', datetime('now')) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
            .execute(&*pool).await.unwrap();
            
        return Ok("pro".to_string());
    }

    Err("Could not connect to licensing server and license is not a valid development mock (e.g. AP-PRO-XXXX)".to_string())
}

const EXTRACT_COOKIE_SCRIPT: &str = r#"
import asyncio
import json
import sys
from playwright.async_api import async_playwright

async def main():
    platform_id = sys.argv[1] if len(sys.argv) > 1 else ""
    domain_map = {
        "xhs": ["xiaohongshu.com", "creator.xiaohongshu.com"],
        "douyin": ["douyin.com", "creator.douyin.com"],
        "bilibili": ["bilibili.com", "member.bilibili.com"],
        "weibo": ["weibo.com", "weibo.cn"],
        "zhihu": ["zhihu.com", "zhuanlan.zhihu.com"],
        "toutiao": ["toutiao.com", "mp.toutiao.com"],
        "baijiahao": ["baidu.com", "baijiahao.baidu.com"]
    }
    
    domains = domain_map.get(platform_id, [])
    
    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
            contexts = browser.contexts
            if not contexts:
                print(json.dumps({"success": False, "error": "没有发现活跃的浏览器窗口。请先启动 Chrome 并登录。"}))
                return
            
            cookies = await contexts[0].cookies()
            if domains:
                filtered_cookies = [c for c in cookies if any(d in c.get("domain", "") for d in domains)]
                target_cookies = filtered_cookies
            else:
                target_cookies = cookies
            
            if not target_cookies:
                print(json.dumps({"success": False, "error": f"未在浏览器中找到对应域名的 Cookie。请确保已登录该平台并保持页面打开。"}))
                return
            
            # Check for critical session keys to confirm login status
            session_keys = {
                "xhs": ["web_session", "access-token-creator.xiaohongshu.com", "galaxy_creator_session_id"],
                "douyin": ["sessionid"],
                "bilibili": ["SESSDATA"],
                "weibo": ["SUB"],
                "zhihu": ["z_c0"],
                "toutiao": ["sessionid"],
                "baijiahao": ["BDUSS"]
            }
            required_keys = session_keys.get(platform_id, [])
            logged_in = any(any(c.get("name") == k for c in target_cookies) for k in required_keys)
            
            if not logged_in:
                print(json.dumps({"success": False, "logged_in": False, "error": "检测到未登录，请在网页中完成扫码登录或密码登录。"}))
                return
                
            print(json.dumps({"success": True, "logged_in": True, "cookies": target_cookies}))
            
    except Exception as e:
        print(json.dumps({"success": False, "error": f"CDP 连接或提取失败: {str(e)}"}))

if __name__ == "__main__":
    asyncio.run(main())
"#;

#[tauri::command]
pub async fn extract_cookie_via_cdp(
    app_handle: AppHandle,
    platform_id: String,
) -> Result<serde_json::Value, String> {
    let result_str = crate::sidecar::run_python_script(
        &app_handle,
        EXTRACT_COOKIE_SCRIPT,
        &[&platform_id],
    )
    .await
    .map_err(|e| format!("Sidecar execution error: {:?}", e))?;

    let parsed: serde_json::Value = serde_json::from_str(&result_str)
        .map_err(|e| format!("Failed to parse Python output: {}. Raw: {}", e, result_str))?;

    Ok(parsed)
}

#[tauri::command]
pub async fn delete_draft(pool: State<'_, SqlitePool>, id: String) -> Result<(), String> {
    sqlx::query("DELETE FROM drafts WHERE id = ?")
        .bind(id)
        .execute(&*pool)
        .await
        .map_err(|e| format!("Database error: {:?}", e))?;
    Ok(())
}

#[tauri::command]
pub async fn delete_account(pool: State<'_, SqlitePool>, id: String) -> Result<(), String> {
    sqlx::query("DELETE FROM accounts WHERE id = ?")
        .bind(id)
        .execute(&*pool)
        .await
        .map_err(|e| format!("Database error: {:?}", e))?;
    Ok(())
}

#[tauri::command]
pub async fn select_media_files() -> Result<Vec<String>, String> {
    let files = rfd::FileDialog::new()
        .add_filter("Media Files", &["png", "jpg", "jpeg", "gif", "mp4", "mov", "webm"])
        .pick_files();
        
    match files {
        Some(paths) => {
            let path_strs = paths.into_iter()
                .map(|p| p.to_string_lossy().into_owned())
                .collect();
            Ok(path_strs)
        }
        None => Ok(Vec::new())
    }
}

#[tauri::command]
pub async fn cancel_scheduled_task(pool: State<'_, SqlitePool>, task_id: String) -> Result<(), String> {
    sqlx::query("UPDATE publish_tasks SET status = 'cancelled', completed_at = datetime('now') WHERE id = ? AND status = 'pending'")
        .bind(&task_id)
        .execute(&*pool)
        .await
        .map_err(|e| format!("Database error: {:?}", e))?;
    Ok(())
}

#[tauri::command]
pub async fn list_scheduled_tasks(pool: State<'_, SqlitePool>) -> Result<serde_json::Value, String> {
    let rows = sqlx::query(
        "SELECT t.id, t.status, t.scheduled_at, t.publish_url, t.error_message,
                d.title as draft_title, d.content as draft_content,
                a.account_name, a.platform_name, a.platform_id
         FROM publish_tasks t
         JOIN drafts d ON t.draft_id = d.id
         JOIN accounts a ON t.account_id = a.id
         WHERE t.scheduled_at IS NOT NULL
         ORDER BY t.scheduled_at ASC"
    )
    .fetch_all(&*pool)
    .await
    .map_err(|e| format!("Database error: {:?}", e))?;

    let mut tasks = Vec::new();
    for row in rows {
        tasks.push(json!({
            "id": row.get::<String, _>("id"),
            "status": row.get::<String, _>("status"),
            "scheduled_at": row.get::<Option<String>, _>("scheduled_at"),
            "publish_url": row.get::<Option<String>, _>("publish_url"),
            "error_message": row.get::<Option<String>, _>("error_message"),
            "draft_title": row.get::<String, _>("draft_title"),
            "draft_content": row.get::<String, _>("draft_content"),
            "account_name": row.get::<String, _>("account_name"),
            "platform_name": row.get::<String, _>("platform_name"),
            "platform_id": row.get::<String, _>("platform_id")
        }));
    }

    Ok(serde_json::Value::Array(tasks))
}

#[tauri::command]
pub async fn get_publish_stats(
    pool: State<'_, SqlitePool>,
    days: Option<i32>,
    platform_id: Option<String>,
) -> Result<serde_json::Value, String> {
    // KPI totals
    let total_row = sqlx::query(
        "SELECT COUNT(*) as total,
                SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) as success_count,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as fail_count,
                COUNT(DISTINCT account_id) as active_accounts
         FROM publish_tasks
         WHERE status IN ('success', 'failed')"
    )
    .fetch_one(&*pool)
    .await
    .map_err(|e| format!("Database error: {:?}", e))?;

    let total: i64 = total_row.get("total");
    let success_count: i64 = total_row.get("success_count");
    let fail_count: i64 = total_row.get("fail_count");
    let active_accounts: i64 = total_row.get("active_accounts");

    // Platform count
    let platform_count_row = sqlx::query(
        "SELECT COUNT(DISTINCT a.platform_id) as platform_count
         FROM publish_tasks t JOIN accounts a ON t.account_id = a.id
         WHERE t.status IN ('success', 'failed')"
    )
    .fetch_one(&*pool)
    .await
    .map_err(|e| format!("Database error: {:?}", e))?;
    let platform_count: i64 = platform_count_row.get("platform_count");

    // Daily stats for chart (last N days)
    let num_days = days.unwrap_or(7);
    let daily_query = format!(
        "SELECT date, platform_id, SUM(success_count) as successes, SUM(fail_count) as failures
         FROM publish_stats
         WHERE date >= date('now', '-{} days')
         {} 
         GROUP BY date, platform_id
         ORDER BY date ASC",
        num_days,
        platform_id.as_ref().map(|p| format!("AND platform_id = '{}'", p)).unwrap_or_default()
    );

    let daily_rows = sqlx::query(&daily_query)
        .fetch_all(&*pool)
        .await
        .map_err(|e| format!("Database error: {:?}", e))?;

    let mut daily_stats = Vec::new();
    for row in daily_rows {
        daily_stats.push(json!({
            "date": row.get::<String, _>("date"),
            "platform_id": row.get::<String, _>("platform_id"),
            "successes": row.get::<i64, _>("successes"),
            "failures": row.get::<i64, _>("failures")
        }));
    }

    // Platform distribution
    let platform_dist_rows = sqlx::query(
        "SELECT a.platform_id, a.platform_name, COUNT(*) as count
         FROM publish_tasks t JOIN accounts a ON t.account_id = a.id
         WHERE t.status = 'success'
         GROUP BY a.platform_id
         ORDER BY count DESC"
    )
    .fetch_all(&*pool)
    .await
    .map_err(|e| format!("Database error: {:?}", e))?;

    let mut platform_dist = Vec::new();
    for row in platform_dist_rows {
        platform_dist.push(json!({
            "platform_id": row.get::<String, _>("platform_id"),
            "platform_name": row.get::<String, _>("platform_name"),
            "count": row.get::<i64, _>("count")
        }));
    }

    // Recent tasks
    let recent_rows = sqlx::query(
        "SELECT t.id, t.status, t.publish_url, t.error_message, t.completed_at, t.run_at,
                d.title as draft_title, a.account_name, a.platform_name, a.platform_id
         FROM publish_tasks t
         JOIN drafts d ON t.draft_id = d.id
         JOIN accounts a ON t.account_id = a.id
         WHERE t.status IN ('success', 'failed')
         ORDER BY t.completed_at DESC
         LIMIT 20"
    )
    .fetch_all(&*pool)
    .await
    .map_err(|e| format!("Database error: {:?}", e))?;

    let mut recent_tasks = Vec::new();
    for row in recent_rows {
        recent_tasks.push(json!({
            "id": row.get::<String, _>("id"),
            "status": row.get::<String, _>("status"),
            "publish_url": row.get::<Option<String>, _>("publish_url"),
            "error_message": row.get::<Option<String>, _>("error_message"),
            "completed_at": row.get::<Option<String>, _>("completed_at"),
            "run_at": row.get::<Option<String>, _>("run_at"),
            "draft_title": row.get::<String, _>("draft_title"),
            "account_name": row.get::<String, _>("account_name"),
            "platform_name": row.get::<String, _>("platform_name"),
            "platform_id": row.get::<String, _>("platform_id")
        }));
    }

    Ok(json!({
        "kpi": {
            "total_publishes": total,
            "success_count": success_count,
            "fail_count": fail_count,
            "success_rate": if total > 0 { (success_count as f64 / total as f64 * 100.0).round() } else { 0.0 },
            "platform_count": platform_count,
            "active_accounts": active_accounts
        },
        "daily_stats": daily_stats,
        "platform_distribution": platform_dist,
        "recent_tasks": recent_tasks
    }))
}

#[tauri::command]
pub async fn batch_delete_drafts(pool: State<'_, SqlitePool>, ids: Vec<String>) -> Result<(), String> {
    for id in ids {
        sqlx::query("DELETE FROM drafts WHERE id = ?")
            .bind(&id)
            .execute(&*pool)
            .await
            .map_err(|e| format!("Database error: {:?}", e))?;
    }
    Ok(())
}

#[tauri::command]
pub async fn duplicate_draft(pool: State<'_, SqlitePool>, source_id: String) -> Result<String, String> {
    let row = sqlx::query("SELECT title, content, tags, media_files, category FROM drafts WHERE id = ?")
        .bind(&source_id)
        .fetch_one(&*pool)
        .await
        .map_err(|e| format!("Database error: {:?}", e))?;

    let new_id = uuid::Uuid::new_v4().to_string();
    let title: String = row.get("title");
    let content: String = row.get("content");
    let tags: String = row.get("tags");
    let media_files: String = row.get("media_files");
    let category: Option<String> = row.try_get("category").ok();

    sqlx::query(
        "INSERT INTO drafts (id, title, content, tags, media_files, category, status) VALUES (?, ?, ?, ?, ?, ?, 'draft')"
    )
    .bind(&new_id)
    .bind(format!("{} (副本)", title))
    .bind(&content)
    .bind(&tags)
    .bind(&media_files)
    .bind(category.unwrap_or_default())
    .execute(&*pool)
    .await
    .map_err(|e| format!("Database error: {:?}", e))?;

    Ok(new_id)
}

#[tauri::command]
pub async fn submit_feedback(
    pool: State<'_, SqlitePool>,
    rating: String,
    content: String,
    contact: String,
    include_logs: bool,
    logs: String,
) -> Result<String, String> {
    // 1. Get webhook URL from env
    let mut webhook_url = std::env::var("FEEDBACK_WEBHOOK_URL").ok();

    // 2. If not in env, check DB
    if webhook_url.is_none() {
        let row = sqlx::query("SELECT value FROM local_config WHERE key = 'feedback_webhook_url'")
            .fetch_optional(&*pool)
            .await
            .unwrap_or(None);
        if let Some(r) = row {
            let val: String = r.get("value");
            if !val.trim().is_empty() {
                webhook_url = Some(val);
            }
        }
    }

    let os_info = std::env::consts::OS;
    let arch_info = std::env::consts::ARCH;
    let app_version = "0.1.0";

    // 3. If no webhook URL, enter Mock mode
    let webhook_url = match webhook_url {
        Some(url) => url,
        None => {
            println!("\n================ [MOCK FEEDBACK SUBMITTED] ================");
            println!("评分: {}", rating);
            println!("反馈内容: {}", content);
            println!("联系方式: {}", contact);
            println!("附带日志: {}", if include_logs { "是" } else { "否" });
            println!("OS: {}, ARCH: {}, APP_VERSION: {}", os_info, arch_info, app_version);
            if include_logs && !logs.is_empty() {
                println!("--- 日志片段 ---");
                println!("{}", logs);
            }
            println!("===========================================================\n");
            return Ok("MOCK_SUCCESS".to_string());
        }
    };

    // 4. Send to Webhook
    let client = reqwest::Client::new();
    let is_feishu = webhook_url.contains("feishu.cn") || webhook_url.contains("larkoffice.com");
    let is_wecom = webhook_url.contains("qyapi.weixin.qq.com");

    let response = if is_feishu {
        let mut card_elements = vec![
            serde_json::json!({
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": format!("**评分**: {}\n**联系方式**: {}\n**反馈建议**: {}\n**环境信息**: {} ({}) | v{}", rating, contact, content, os_info, arch_info, app_version)
                }
            })
        ];
        if include_logs && !logs.is_empty() {
            card_elements.push(serde_json::json!({
                "tag": "hr"
            }));
            card_elements.push(serde_json::json!({
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": format!("**系统诊断日志**:\n```\n{}\n```", logs)
                }
            }));
        }

        client.post(&webhook_url)
            .json(&serde_json::json!({
                "msg_type": "interactive",
                "card": {
                    "header": {
                        "title": {
                            "tag": "plain_text",
                            "content": "💬 Ate Lite 用户反馈建议"
                        },
                        "template": "blue"
                    },
                    "elements": card_elements
                }
            }))
            .send()
            .await
    } else if is_wecom {
        let log_md = if include_logs && !logs.is_empty() {
            format!("\n\n> **系统诊断日志**:\n> ```\n> {}\n> ```", logs)
        } else {
            "".to_string()
        };

        let content_str = format!(
            "### 💬 Ate Lite 用户反馈建议\n- **评分**: {}\n- **联系方式**: {}\n- **反馈建议**: {}\n- **环境信息**: {} ({}) | v{}{}",
            rating, contact, content, os_info, arch_info, app_version, log_md
        );

        client.post(&webhook_url)
            .json(&serde_json::json!({
                "msgtype": "markdown",
                "markdown": {
                    "content": content_str
                }
            }))
            .send()
            .await
    } else {
        client.post(&webhook_url)
            .json(&serde_json::json!({
                "rating": rating,
                "content": content,
                "contact": contact,
                "os": os_info,
                "arch": arch_info,
                "app_version": app_version,
                "logs": if include_logs { Some(logs) } else { None }
            }))
            .send()
            .await
    };

    match response {
        Ok(res) => {
            if res.status().is_success() {
                Ok("SUCCESS".to_string())
            } else {
                let status = res.status();
                let text = res.text().await.unwrap_or_default();
                Err(format!("发送反馈失败，状态码: {}, 响应: {}", status, text))
            }
        }
        Err(e) => Err(format!("网络请求失败: {:?}", e))
    }
}


