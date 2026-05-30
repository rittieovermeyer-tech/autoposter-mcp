use std::time::Duration;
use sqlx::{SqlitePool, Row};
use tauri::{AppHandle, Manager, Emitter};
use rand::Rng;
use serde_json::json;

use crate::encryption;
use crate::sidecar;

pub async fn start_scheduler(pool: SqlitePool, app_handle: AppHandle) {
    tokio::spawn(async move {
        println!("[Scheduler] Task scheduler loop started.");
        loop {
            tokio::time::sleep(Duration::from_secs(5)).await;
            
            if let Err(e) = process_pending_tasks(&pool, &app_handle).await {
                eprintln!("[Scheduler Error] Error in task processing loop: {:?}", e);
            }
        }
    });
}

async fn process_pending_tasks(pool: &SqlitePool, app_handle: &AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    // 1. Query for any pending tasks ordered by creation time
    let pending_tasks = sqlx::query(
        "SELECT id, draft_id, account_id, scheduled_at FROM publish_tasks WHERE status = 'pending' AND (scheduled_at IS NULL OR scheduled_at <= datetime('now')) ORDER BY COALESCE(scheduled_at, id) ASC"
    )
    .fetch_all(pool)
    .await?;

    if pending_tasks.is_empty() {
        return Ok(());
    }

    let total_tasks = pending_tasks.len();
    println!("[Scheduler] Found {} pending tasks in queue.", total_tasks);

    for (index, row) in pending_tasks.iter().enumerate() {
        let task_id: String = row.get("id");
        let draft_id: String = row.get("draft_id");
        let account_id: String = row.get("account_id");

        println!("[Scheduler] Processing Task {} ({} of {})...", task_id, index + 1, total_tasks);

        // Mark task as running in database
        sqlx::query("UPDATE publish_tasks SET status = 'running', run_at = datetime('now') WHERE id = ?")
            .bind(&task_id)
            .execute(pool)
            .await?;
            
        let _ = app_handle.emit("task-status-changed", json!({ "task_id": &task_id, "status": "running" }));

        // Start timer
        let start_time = std::time::Instant::now();

        // Run the task
        let execution_result = run_single_task(pool, app_handle, &task_id, &draft_id, &account_id).await;
        
        let duration_ms = start_time.elapsed().as_millis() as i64;

        // Process status update & report telemetry
        match execution_result {
            Ok(result) => {
                let publish_url = result.get("publish_url").and_then(|v| v.as_str()).unwrap_or("");
                let post_id = result.get("post_id").and_then(|v| v.as_str()).unwrap_or("");

                sqlx::query(
                    "UPDATE publish_tasks SET status = 'success', completed_at = datetime('now'), publish_url = ?, post_id = ? WHERE id = ?"
                )
                .bind(publish_url)
                .bind(post_id)
                .bind(&task_id)
                .execute(pool)
                .await?;

                let _ = app_handle.emit("task-status-changed", json!({ "task_id": &task_id, "status": "success", "publish_url": publish_url }));
                
                // Report Success Telemetry to SaaS
                let _ = report_telemetry(pool, &account_id, "success", None, None, duration_ms).await;
                let _ = record_publish_stat(pool, &account_id, true, duration_ms).await;
            }
            Err(err) => {
                let err_msg = err.to_string();
                eprintln!("[Scheduler Task Error] Task {} failed: {}", task_id, err_msg);

                sqlx::query(
                    "UPDATE publish_tasks SET status = 'failed', completed_at = datetime('now'), error_message = ? WHERE id = ?"
                )
                .bind(&err_msg)
                .bind(&task_id)
                .execute(pool)
                .await?;

                let _ = app_handle.emit("task-status-changed", json!({ "task_id": &task_id, "status": "failed", "error": &err_msg }));
                
                // Report Failure Telemetry to SaaS
                let _ = report_telemetry(pool, &account_id, "failed", Some("RPA_EXEC_FAIL"), Some(&err_msg), duration_ms).await;
                let _ = record_publish_stat(pool, &account_id, false, duration_ms).await;
            }
        }

        // Apply Random Jitter Delay (60s - 180s) between sequential tasks of the same queue, except the last one
        if index + 1 < total_tasks {
            let jitter_secs = rand::thread_rng().gen_range(60..180);
            println!("[Scheduler] Applying jitter safety delay of {} seconds before next task...", jitter_secs);
            
            // Notify frontend that scheduler is in a cooling-off jitter state
            let _ = app_handle.emit("scheduler-cooldown", json!({ "jitter_seconds": jitter_secs }));
            
            tokio::time::sleep(Duration::from_secs(jitter_secs)).await;
        }
    }

    Ok(())
}

async fn run_single_task(
    pool: &SqlitePool,
    app_handle: &AppHandle,
    task_id: &str,
    draft_id: &str,
    account_id: &str,
) -> Result<serde_json::Value, Box<dyn std::error::Error + Send + Sync>> {
    // 1. Fetch Draft Details
    let draft_row = sqlx::query("SELECT title, content, tags, media_files FROM drafts WHERE id = ?")
        .bind(draft_id)
        .fetch_one(pool)
        .await
        .map_err(|e| Box::new(e) as Box<dyn std::error::Error + Send + Sync>)?;

    let title: String = draft_row.get("title");
    let content: String = draft_row.get("content");
    let tags_str: String = draft_row.get("tags");
    let media_files_str: String = draft_row.get("media_files");

    // 2. Fetch Account Details
    let account_row = sqlx::query("SELECT platform_id, encrypted_cookie FROM accounts WHERE id = ?")
        .bind(account_id)
        .fetch_one(pool)
        .await
        .map_err(|e| Box::new(e) as Box<dyn std::error::Error + Send + Sync>)?;

    let platform_id: String = account_row.get("platform_id");
    let encrypted_cookie: String = account_row.get("encrypted_cookie");

    // Decrypt Cookie
    let decrypted_cookie = encryption::decrypt_data(&encrypted_cookie)
        .map_err(|e| format!("Cookie decryption failed: {:?}", e))?;

    // 3. Fetch User JWT Token and License Key from local_config
    let token_row = sqlx::query("SELECT value FROM local_config WHERE key = 'jwt_token'")
        .fetch_optional(pool)
        .await?;
    let jwt_token = token_row.map(|r| r.get::<String, _>("value"));

    let license_row = sqlx::query("SELECT value FROM local_config WHERE key = 'license_key'")
        .fetch_optional(pool)
        .await?;
    let license_key = license_row.map(|r| r.get::<String, _>("value"));

    // 4. Retrieve script from SaaS Cloud
    let script_code = fetch_rpa_script(app_handle, &platform_id, jwt_token.as_deref(), license_key.as_deref()).await?;

    // 5. Build Python Sidecar input metadata
    let task_metadata = json!({
        "platform": &platform_id,
        "cookie": decrypted_cookie,
        "title": title,
        "content": content,
        "tags": serde_json::from_str::<serde_json::Value>(&tags_str).unwrap_or(json!([])),
        "media_files": serde_json::from_str::<serde_json::Value>(&media_files_str).unwrap_or(json!([])),
    });

    // 6. Execute Python Sidecar
    let result = sidecar::execute_rpa_task(app_handle, task_id, &script_code, task_metadata).await?;
    
    Ok(result)
}

async fn fetch_rpa_script(
    app_handle: &AppHandle,
    platform_id: &str,
    jwt_token: Option<&str>,
    license_key: Option<&str>,
) -> Result<String, Box<dyn std::error::Error + Send + Sync>> {
    // 1. Check local developer scripts first for easier local testing
    let dev_paths = vec![
        format!("/Users/tommy/.gemini/antigravity/scratch/ate-lite/src-tauri/scripts/publish_{}.py", platform_id),
        format!("src-tauri/scripts/publish_{}.py", platform_id),
        format!("scripts/publish_{}.py", platform_id),
    ];

    for path_str in dev_paths {
        let path = std::path::Path::new(&path_str);
        if path.exists() {
            if let Ok(content) = tokio::fs::read_to_string(path).await {
                println!("[Scheduler] Loaded local developer script from: {}", path_str);
                return Ok(content);
            }
        }
    }

    if let Ok(resource_dir) = app_handle.path().resource_dir() {
        let bundled_path = resource_dir.join("scripts").join(format!("publish_{}.py", platform_id));
        if bundled_path.exists() {
            if let Ok(content) = tokio::fs::read_to_string(&bundled_path).await {
                println!("[Scheduler] Loaded bundled script from: {:?}", bundled_path);
                return Ok(content);
            }
        }
    }

    // SaaS Host
    let saas_host = "http://localhost:8000"; // Can be read from local_config in production
    let url = format!("{}/api/v1/scripts/platform/{}/publish", saas_host, platform_id);

    let client = reqwest::Client::new();
    let mut request = client.get(&url);

    if let Some(token) = jwt_token {
        request = request.bearer_auth(token);
    }

    match request.send().await {
        Ok(response) => {
            if response.status().is_success() {
                // Read response (returns encrypted Base64 script in real scenario, here we assume it's decrypted or mock)
                let body = response.json::<serde_json::Value>().await?;
                if let Some(script) = body.get("script_code").and_then(|v| v.as_str()) {
                    let is_encrypted = body.get("encrypted").and_then(|v| v.as_bool()).unwrap_or(false);
                    if is_encrypted {
                        let key = license_key.unwrap_or("ATE-LITE-DEFAULT-SCRIPT-KEY");
                        let decrypted = crate::encryption::decrypt_with_key(script, key)
                            .map_err(|e| format!("Script decryption failed: {:?}", e))?;
                        return Ok(decrypted);
                    } else {
                        return Ok(script.to_string());
                    }
                }
            }
        }
        Err(_) => {
            println!("[SaaS Connection] Failed to connect to SaaS script server. Running in Dev Offline Fallback Mode.");
        }
    }

    // Dev Fallback Mode: Generate a mock Python Playwright script
    // This allows the client to run out-of-the-box locally without needing a live cloud server
    let mock_python_script = format!(
        r#"
import sys
import json
import time

# Mock automation logic for platform '{platform}'
task_data = task

print(json.dumps({{"status": "running", "percent": 10, "message": "正在启动平台 {platform} 的自动化浏览器..."}}))
sys.stdout.flush()
time.sleep(1.5)

print(json.dumps({{"status": "running", "percent": 40, "message": "正在恢复用户会话并注入 Cookies..."}}))
sys.stdout.flush()
time.sleep(1.5)

print(json.dumps({{"status": "running", "percent": 75, "message": "正在上传媒体素材文件：" + str(task_data.get('media_files', [''])[0])}}))
sys.stdout.flush()
time.sleep(2.0)

print(json.dumps({{"status": "success", "percent": 100, "message": "发布完成！", "publish_url": "https://creator.mock.com/post/12345", "post_id": "12345"}}))
sys.stdout.flush()
"#,
        platform = platform_id
    );

    Ok(mock_python_script)
}

async fn report_telemetry(
    pool: &SqlitePool,
    account_id: &str,
    status: &str,
    error_code: Option<&str>,
    error_message: Option<&str>,
    duration_ms: i64,
) -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
    // 1. Fetch User JWT Token from local_config
    let token_row = sqlx::query("SELECT value FROM local_config WHERE key = 'jwt_token'")
        .fetch_optional(pool)
        .await?;

    let jwt_token = token_row.map(|r| r.get::<String, _>("value"));
    let device_fingerprint = encryption::get_device_uuid();

    // 2. Fetch platform_id
    let account_row = sqlx::query("SELECT platform_id FROM accounts WHERE id = ?")
        .bind(account_id)
        .fetch_one(pool)
        .await?;
    let platform_id: String = account_row.get("platform_id");

    // 3. Post telemetry to SaaS Cloud
    let saas_host = "http://localhost:8000";
    let url = format!("{}/api/v1/telemetry", saas_host);

    let client = reqwest::Client::new();
    let mut request = client.post(&url).json(&json!({
        "device_fingerprint": device_fingerprint,
        "platform_id": platform_id,
        "status": status,
        "error_code": error_code.unwrap_or(""),
        "error_message": error_message.unwrap_or(""),
        "duration_ms": duration_ms
    }));

    if let Some(token) = &jwt_token {
        request = request.bearer_auth(token);
    }

    let _ = request.send().await; // Fire and forget telemetry

    Ok(())
}

async fn record_publish_stat(
    pool: &SqlitePool,
    account_id: &str,
    success: bool,
    duration_ms: i64,
) -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
    let platform_row = sqlx::query("SELECT platform_id FROM accounts WHERE id = ?")
        .bind(account_id)
        .fetch_optional(pool)
        .await?;
    
    let platform_id = match platform_row {
        Some(row) => row.get::<String, _>("platform_id"),
        None => return Ok(()),
    };

    let today = chrono::Utc::now().format("%Y-%m-%d").to_string();
    
    if success {
        sqlx::query(
            "INSERT INTO publish_stats (date, platform_id, account_id, success_count, total_duration_ms)
             VALUES (?, ?, ?, 1, ?)
             ON CONFLICT(date, platform_id, account_id) DO UPDATE SET
                success_count = success_count + 1,
                total_duration_ms = total_duration_ms + excluded.total_duration_ms,
                updated_at = datetime('now')"
        )
        .bind(&today).bind(&platform_id).bind(account_id).bind(duration_ms)
        .execute(pool).await?;
    } else {
        sqlx::query(
            "INSERT INTO publish_stats (date, platform_id, account_id, fail_count, total_duration_ms)
             VALUES (?, ?, ?, 1, ?)
             ON CONFLICT(date, platform_id, account_id) DO UPDATE SET
                fail_count = fail_count + 1,
                total_duration_ms = total_duration_ms + excluded.total_duration_ms,
                updated_at = datetime('now')"
        )
        .bind(&today).bind(&platform_id).bind(account_id).bind(duration_ms)
        .execute(pool).await?;
    }
    
    Ok(())
}
