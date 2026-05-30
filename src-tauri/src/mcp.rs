use axum::{
    extract::State,
    response::sse::{Event, KeepAlive, Sse},
    routing::{get, post},
    Json, Router,
    http::Uri,
};
use sqlx::{SqlitePool, Row};
use std::convert::Infallible;
use std::net::SocketAddr;
use tokio::sync::broadcast;
use tokio_stream::StreamExt;
use tauri::{AppHandle, Emitter};
use serde_json::json;

#[derive(Clone)]
struct AppState {
    pool: SqlitePool,
    app_handle: AppHandle,
    tx: broadcast::Sender<String>,
}

pub async fn start_mcp_server(pool: SqlitePool, app_handle: AppHandle) {
    let (tx, _) = broadcast::channel(100);
    let state = AppState { pool, app_handle, tx };

    let app = Router::new()
        .route("/mcp/sse", get(sse_handler))
        .route("/mcp/sse/", get(sse_handler))
        .route("/mcp/message", post(message_handler))
        .route("/mcp/message/", post(message_handler))
        .route("/sse", get(sse_handler))
        .route("/sse/", get(sse_handler))
        .route("/message", post(message_handler))
        .route("/message/", post(message_handler))
        .with_state(state);

    let addr = SocketAddr::from(([127, 0, 0, 1], 3015));
    println!("[MCP Server] Listening on http://{}", addr);

    tokio::spawn(async move {
        let listener = match tokio::net::TcpListener::bind(&addr).await {
            Ok(l) => l,
            Err(e) => {
                eprintln!("[MCP Server] Failed to bind port: {:?}", e);
                return;
            }
        };
        if let Err(e) = axum::serve(listener, app).await {
            eprintln!("[MCP Server] Server error: {:?}", e);
        }
    });
}

// GET /mcp/sse or /sse
async fn sse_handler(
    State(state): State<AppState>,
    uri: Uri,
) -> Sse<impl tokio_stream::Stream<Item = Result<Event, Infallible>>> {
    println!("[MCP Server] SSE Client connected from URI path: {}", uri.path());
    
    let endpoint_url = if uri.path().contains("/mcp") {
        "/mcp/message"
    } else {
        "/message"
    };

    // First, send the endpoint event to tell the client where to send POST messages
    let endpoint_event = Event::default()
        .event("endpoint")
        .data(endpoint_url);

    let first_stream = tokio_stream::once(Ok(endpoint_event));

    let rx = state.tx.subscribe();
    let broadcast_stream = tokio_stream::wrappers::BroadcastStream::new(rx)
        .filter_map(|item| {
            match item {
                Ok(msg) => Some(Ok(Event::default().data(msg))),
                Err(_) => None,
            }
        });

    let full_stream = tokio_stream::StreamExt::chain(first_stream, broadcast_stream);

    Sse::new(full_stream).keep_alive(KeepAlive::default())
}

// POST /mcp/message
async fn message_handler(
    State(state): State<AppState>,
    Json(payload): Json<serde_json::Value>,
) -> Json<serde_json::Value> {
    let id = payload.get("id").cloned().unwrap_or(serde_json::Value::Null);
    let method = payload.get("method").and_then(|v| v.as_str()).unwrap_or("");

    match method {
        "initialize" => {
            Json(json!({
                "jsonrpc": "2.0",
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {
                        "tools": {}
                    },
                    "serverInfo": {
                        "name": "ate-lite-mcp",
                        "version": "1.0.1"
                    }
                },
                "id": id
            }))
        }
        "notifications/initialized" => {
            Json(json!({
                "jsonrpc": "2.0",
                "result": null,
                "id": id
            }))
        }
        "tools/list" => {
            Json(json!({
                "jsonrpc": "2.0",
                "result": {
                    "tools": [
                        {
                            "name": "list_linked_accounts",
                            "description": "List all linked social media accounts on this machine",
                            "inputSchema": {
                                "type": "object",
                                "properties": {}
                            }
                        },
                        {
                            "name": "publish_content",
                            "description": "Publish a post (text/images/video) to one or more linked accounts",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "account_ids": {
                                        "type": "array",
                                        "items": { "type": "string" },
                                        "description": "List of account UUIDs to publish to"
                                    },
                                    "title": { "type": "string", "description": "Title of the post" },
                                    "content": { "type": "string", "description": "Body text of the post" },
                                    "tags": {
                                        "type": "array",
                                        "items": { "type": "string" },
                                        "description": "List of tags / topics"
                                    },
                                    "media_files": {
                                        "type": "array",
                                        "items": { "type": "string" },
                                        "description": "List of absolute local paths to images or video files"
                                    }
                                },
                                "required": ["account_ids", "title", "content"]
                            }
                        },
                        {
                            "name": "get_system_status",
                            "description": "Get quota usage limits, active queue counts, and license tier info",
                            "inputSchema": {
                                "type": "object",
                                "properties": {}
                            }
                        },
                        {
                            "name": "get_publish_status",
                            "description": "Get the real-time status of a scheduled publish task",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "task_id": {
                                        "type": "string",
                                        "description": "The task UUID returned by publish_content"
                                    }
                                },
                                "required": ["task_id"]
                            }
                        }
                    ]
                },
                "id": id
            }))
        }
        "tools/call" => {
            let params = payload.get("params").cloned().unwrap_or(json!({}));
            let tool_name = params.get("name").and_then(|v| v.as_str()).unwrap_or("");
            let arguments = params.get("arguments").cloned().unwrap_or(json!({}));

            let result = match tool_name {
                "list_linked_accounts" => handle_list_accounts(&state.pool).await,
                "publish_content" => handle_publish_content(&state.pool, &state.app_handle, arguments).await,
                "get_system_status" => handle_get_status(&state.pool).await,
                "get_publish_status" => handle_get_publish_status(&state.pool, arguments).await,
                _ => Err(format!("Unknown tool: {}", tool_name).into()),
            };

            match result {
                Ok(content) => Json(json!({
                    "jsonrpc": "2.0",
                    "result": { "content": content },
                    "id": id
                })),
                Err(e) => Json(json!({
                    "jsonrpc": "2.0",
                    "error": { "code": -32603, "message": e.to_string() },
                    "id": id
                })),
            }
        }
        _ => Json(json!({
            "jsonrpc": "2.0",
            "error": { "code": -32601, "message": format!("Method not found: {}", method) },
            "id": id
        })),
    }
}

async fn handle_list_accounts(pool: &SqlitePool) -> Result<serde_json::Value, Box<dyn std::error::Error>> {
    let rows = sqlx::query("SELECT id, platform_id, platform_name, account_name, status FROM accounts")
        .fetch_all(pool)
        .await?;

    let mut accounts = Vec::new();
    for row in rows {
        let id: String = row.get("id");
        let platform_id: String = row.get("platform_id");
        let platform_name: String = row.get("platform_name");
        let account_name: String = row.get("account_name");
        let status: i32 = row.get("status");

        accounts.push(json!({
            "account_id": id,
            "platform_id": platform_id,
            "platform_name": platform_name,
            "account_name": account_name,
            "status": if status == 1 { "online" } else { "offline" }
        }));
    }

    Ok(json!([{
        "type": "text",
        "text": serde_json::to_string_pretty(&accounts)?
    }]))
}

async fn handle_publish_content(
    pool: &SqlitePool,
    app_handle: &AppHandle,
    args: serde_json::Value,
) -> Result<serde_json::Value, Box<dyn std::error::Error>> {
    let account_ids = args.get("account_ids")
        .and_then(|v| v.as_array())
        .ok_or("Missing or invalid parameter 'account_ids'")?;
    let title = args.get("title").and_then(|v| v.as_str()).unwrap_or("");
    let content = args.get("content").and_then(|v| v.as_str()).unwrap_or("");
    let tags = args.get("tags").cloned().unwrap_or(json!([]));
    let media_files = args.get("media_files").cloned().unwrap_or(json!([]));

    if account_ids.is_empty() {
        return Err("At least one account ID must be specified.".into());
    }

    // 1. Generate Draft ID
    let draft_id = uuid::Uuid::new_v4().to_string();

    // 2. Insert Draft into local SQLite
    sqlx::query("INSERT INTO drafts (id, title, content, tags, media_files) VALUES (?, ?, ?, ?, ?)")
        .bind(&draft_id)
        .bind(title)
        .bind(content)
        .bind(tags.to_string())
        .bind(media_files.to_string())
        .execute(pool)
        .await?;

    let mut created_tasks = Vec::new();

    // 3. For each account ID, check validity and create task
    for acct_val in account_ids {
        let account_id = acct_val.as_str().ok_or("Invalid account_id in list")?;
        
        // Verify account exists
        let exists = sqlx::query("SELECT 1 FROM accounts WHERE id = ?")
            .bind(account_id)
            .fetch_optional(pool)
            .await?;

        if exists.is_none() {
            return Err(format!("Account not found: {}", account_id).into());
        }

        let task_id = uuid::Uuid::new_v4().to_string();
        
        // Create Publish Task
        sqlx::query("INSERT INTO publish_tasks (id, draft_id, account_id, status) VALUES (?, ?, ?, 'pending')")
            .bind(&task_id)
            .bind(&draft_id)
            .bind(account_id)
            .execute(pool)
            .await?;

        created_tasks.push(task_id);
    }

    // Emit event to update front-end dashboard
    let _ = app_handle.emit("draft-created", json!({ "draft_id": &draft_id, "tasks_count": created_tasks.len() }));

    Ok(json!([{
        "type": "text",
        "text": format!(
            "Success: Created draft {} and scheduled {} publish tasks. Task IDs: {:?}",
            draft_id,
            created_tasks.len(),
            created_tasks
        )
    }]))
}

async fn handle_get_status(pool: &SqlitePool) -> Result<serde_json::Value, Box<dyn std::error::Error>> {
    // Read cached license info from SQLite
    let tier_row = sqlx::query("SELECT value FROM local_config WHERE key = 'license_tier'")
        .fetch_optional(pool)
        .await?;
    let tier = tier_row.map(|r| r.get::<String, _>("value")).unwrap_or_else(|| "free".to_string());

    let count_row = sqlx::query("SELECT COUNT(*) as cnt FROM accounts")
        .fetch_one(pool)
        .await?;
    let linked_accounts: i64 = count_row.get("cnt");

    // Fetch active running tasks count
    let running_row = sqlx::query("SELECT COUNT(*) as cnt FROM publish_tasks WHERE status = 'running'")
        .fetch_one(pool)
        .await?;
    let running_tasks: i64 = running_row.get("cnt");

    // Fetch pending tasks count
    let pending_row = sqlx::query("SELECT COUNT(*) as cnt FROM publish_tasks WHERE status = 'pending'")
        .fetch_one(pool)
        .await?;
    let pending_tasks: i64 = pending_row.get("cnt");

    let status_info = json!({
        "mcp_server": "running",
        "listen_port": 3015,
        "license_tier": tier,
        "linked_accounts_count": linked_accounts,
        "running_tasks_count": running_tasks,
        "pending_tasks_count": pending_tasks,
        "scheduler_status": if running_tasks > 0 { "busy" } else { "idle" },
        "daily_publish_limit": if tier == "free" { 3 } else if tier == "pro" { 50 } else { 99999 }
    });

    Ok(json!([{
        "type": "text",
        "text": serde_json::to_string_pretty(&status_info)?
    }]))
}

async fn handle_get_publish_status(
    pool: &SqlitePool,
    args: serde_json::Value,
) -> Result<serde_json::Value, Box<dyn std::error::Error>> {
    let task_id = args.get("task_id")
        .and_then(|v| v.as_str())
        .ok_or("Missing or invalid parameter 'task_id'")?;

    let row = sqlx::query(
        "SELECT t.id, t.draft_id, t.status, t.publish_url, t.post_id, t.error_message, t.run_at, t.completed_at, a.platform_id, a.account_name
         FROM publish_tasks t 
         JOIN accounts a ON t.account_id = a.id 
         WHERE t.id = ?"
    )
    .bind(task_id)
    .fetch_optional(pool)
    .await?;

    match row {
        Some(r) => {
            let id: String = r.get("id");
            let draft_id: String = r.get("draft_id");
            let status: String = r.get("status");
            let publish_url: Option<String> = r.get("publish_url");
            let post_id: Option<String> = r.get("post_id");
            let error_message: Option<String> = r.get("error_message");
            let run_at: Option<String> = r.get("run_at");
            let completed_at: Option<String> = r.get("completed_at");
            let platform_id: String = r.get("platform_id");
            let account_name: String = r.get("account_name");

            let res_info = json!({
                "task_id": id,
                "draft_id": draft_id,
                "platform": platform_id,
                "account_name": account_name,
                "status": status,
                "publish_url": publish_url,
                "post_id": post_id,
                "error_message": error_message,
                "run_at": run_at,
                "completed_at": completed_at
            });

            Ok(json!([{
                "type": "text",
                "text": serde_json::to_string_pretty(&res_info)?
            }]))
        }
        None => Err(format!("Task not found: {}", task_id).into()),
    }
}
