use sqlx::{SqlitePool, Row};
use serde_json::json;
use std::fs;
use std::process::{Command, Stdio};
use std::io::Write;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    println!("[Test Runner] Connecting to database...");
    let db_path = "/Users/tommy/Library/Application Support/com.tommy.tauri-app/ate_lite.db";
    let pool = SqlitePool::connect(&format!("sqlite:{}", db_path)).await?;

    // 1. 获取最新修改的草稿
    let draft_row = match sqlx::query("SELECT id, title, content, tags, media_files FROM drafts ORDER BY updated_at DESC LIMIT 1")
        .fetch_optional(&pool)
        .await? 
    {
        Some(row) => row,
        None => {
            println!("[Test Runner Error] 数据库中没有草稿，请先在 ATE Lite 前端中保存一篇草稿。");
            return Ok(());
        }
    };
    
    let draft_id: String = draft_row.get("id");
    let title: String = draft_row.get("title");
    let content: String = draft_row.get("content");
    let tags_str: String = draft_row.get("tags");
    let media_files_str: String = draft_row.get("media_files");
    
    println!("[Test Runner] Loaded Draft: '{}' (ID: {})", title, draft_id);

    // 2. 获取最新绑定的微博账号
    let account_row = match sqlx::query("SELECT id, platform_id, account_name, encrypted_cookie FROM accounts WHERE platform_id = 'weibo' ORDER BY updated_at DESC LIMIT 1")
        .fetch_optional(&pool)
        .await?
    {
        Some(row) => row,
        None => {
            println!("[Test Runner Error] 数据库中没有绑定的微博账号，请先在 ATE Lite 前端绑定账号。");
            return Ok(());
        }
    };
    
    let account_id: String = account_row.get("id");
    let platform_id: String = account_row.get("platform_id");
    let account_name: String = account_row.get("account_name");
    let encrypted_cookie: String = account_row.get("encrypted_cookie");
    
    println!("[Test Runner] Loaded Account: '{}' (ID: {})", account_name, account_id);

    // 3. 解密 Cookie
    let decrypted_cookie = ate_lite_client_lib::encryption::decrypt_data(&encrypted_cookie)?;
    println!("[Test Runner] Decrypted cookies successfully. Length: {}", decrypted_cookie.len());

    // 4. 读取本地微博 Python 自动化脚本
    let script_path = "/Users/tommy/.gemini/antigravity/scratch/ate-lite/src-tauri/scripts/publish_weibo.py";
    let script_code = fs::read_to_string(script_path)?;
    println!("[Test Runner] Read publish_weibo.py successfully. Length: {}", script_code.len());

    // 5. 构造元数据
    let task_metadata = json!({
        "platform": &platform_id,
        "cookie": decrypted_cookie,
        "title": title,
        "content": content,
        "tags": serde_json::from_str::<serde_json::Value>(&tags_str).unwrap_or(json!([])),
        "media_files": serde_json::from_str::<serde_json::Value>(&media_files_str).unwrap_or(json!([])),
    });

    println!("[Test Runner] Spawning Python process directly...");
    // 运行虚拟环境中的 Python
    let py_path = "/Users/tommy/.gemini/antigravity/scratch/ate-lite/src-tauri/bin/venv/bin/python";
    let mut child = Command::new(py_path)
        .arg("-c")
        .arg("import sys, json; meta = json.loads(sys.stdin.readline()); code = sys.stdin.read(); exec(code, {'task': meta})")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;

    // 写入 stdin
    let mut stdin = child.stdin.take().unwrap();
    
    // 写入第一行 JSON 任务元数据
    let meta_str = serde_json::to_string(&task_metadata)? + "\n";
    stdin.write_all(meta_str.as_bytes())?;
    
    // 写入脚本源码并关闭 stdin
    stdin.write_all(script_code.as_bytes())?;
    stdin.flush()?;
    drop(stdin);

    println!("[Test Runner] Awaiting Python process output...");
    let output = child.wait_with_output()?;

    println!("--- Python Process Exit Code: {:?} ---", output.status.code());
    println!("--- Python Process Stdout: ---");
    println!("{}", String::from_utf8_lossy(&output.stdout));
    println!("--- Python Process Stderr: ---");
    println!("{}", String::from_utf8_lossy(&output.stderr));

    Ok(())
}
