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

    // 1. 获取最新修改的草稿，如果没有则插入一个
    let draft_row = match sqlx::query("SELECT id, title, content, tags, media_files FROM drafts ORDER BY updated_at DESC LIMIT 1")
        .fetch_optional(&pool)
        .await? 
    {
        Some(row) => row,
        None => {
            println!("[Test Runner] 数据库中没有草稿，正在自动插入一个测试草稿...");
            let mock_id = uuid::Uuid::new_v4().to_string();
            sqlx::query("INSERT INTO drafts (id, title, content, tags, media_files) VALUES (?, ?, ?, ?, ?)")
                .bind(&mock_id)
                .bind("测试抖音标题")
                .bind("这是由自动化测试运行器生成的抖音测试内容。")
                .bind("[\"测试\", \"自动化\"]")
                .bind("[]")
                .execute(&pool)
                .await?;
            sqlx::query("SELECT id, title, content, tags, media_files FROM drafts WHERE id = ?")
                .bind(&mock_id)
                .fetch_one(&pool)
                .await?
        }
    };
    
    let draft_id: String = draft_row.get("id");
    let title: String = draft_row.get("title");
    let content: String = draft_row.get("content");
    let tags_str: String = draft_row.get("tags");
    let media_files_str: String = draft_row.get("media_files");
    
    println!("[Test Runner] Loaded Draft: '{}' (ID: {})", title, draft_id);

    // 2. 获取最新绑定的抖音账号，如果没有则自动插入一个带 Dummy Cookie 的 Mock 账号
    let account_row = match sqlx::query("SELECT id, platform_id, account_name, encrypted_cookie FROM accounts WHERE platform_id = 'douyin' ORDER BY updated_at DESC LIMIT 1")
        .fetch_optional(&pool)
        .await?
    {
        Some(row) => row,
        None => {
            println!("[Test Runner] 数据库中没有抖音账号，正在自动插入一个 Dummy 账号...");
            let mock_acc_id = "douyin_mock_test";
            let dummy_cookies = json!([
                {"name": "sessionid", "value": "dummy_sessionid_val", "domain": ".douyin.com", "path": "/"},
                {"name": "passport_csrf_token", "value": "dummy_csrf_token", "domain": ".douyin.com", "path": "/"},
                {"name": "ttwid", "value": "dummy_ttwid", "domain": ".douyin.com", "path": "/"},
                {"name": "s_v_web_id", "value": "dummy_s_v_web_id", "domain": ".douyin.com", "path": "/"}
            ]).to_string();
            let encrypted_cookie = ate_lite_client_lib::encryption::encrypt_data(&dummy_cookies)?;
            sqlx::query("INSERT INTO accounts (id, platform_id, platform_name, account_name, encrypted_cookie, status) VALUES (?, 'douyin', '抖音', 'Mock 抖音测试账号', ?, 1)")
                .bind(mock_acc_id)
                .bind(&encrypted_cookie)
                .execute(&pool)
                .await?;
            sqlx::query("SELECT id, platform_id, account_name, encrypted_cookie FROM accounts WHERE id = ?")
                .bind(mock_acc_id)
                .fetch_one(&pool)
                .await?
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

    // 4. 读取本地抖音 Python 自动化脚本
    let script_path = "/Users/tommy/.gemini/antigravity/scratch/ate-lite/src-tauri/scripts/publish_douyin.py";
    let script_code = fs::read_to_string(script_path)?;
    println!("[Test Runner] Read publish_douyin.py successfully. Length: {}", script_code.len());

    // 5. 构造元数据 (可通过修改 test_flow 指定运行何种流: "image" / "video" / "text")
    let test_flow = "image";
    let test_media_files = match test_flow {
        "video" => json!(["/Users/tommy/.gemini/antigravity/scratch/dummy_video.mp4"]),
        "image" => json!(["/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/weibo_debug_screenshot.png"]),
        _ => json!([]),
    };
    println!("[Test Runner] Testing flow: '{}', Overriding media_files to: {:?}", test_flow, test_media_files);

    let task_metadata = json!({
        "platform": &platform_id,
        "cookie": decrypted_cookie,
        "title": title,
        "content": content,
        "tags": serde_json::from_str::<serde_json::Value>(&tags_str).unwrap_or(json!([])),
        "media_files": test_media_files,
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
