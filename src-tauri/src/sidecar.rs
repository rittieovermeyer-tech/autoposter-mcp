use std::path::PathBuf;
use std::process::Stdio;
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio::process::Command as TokioCommand;
use tauri::{AppHandle, Manager, Emitter};
use serde::{Deserialize, Serialize};

#[derive(Serialize, Deserialize, Clone)]
pub struct TaskProgress {
    pub task_id: String,
    pub status: String,
    pub percent: Option<u32>,
    pub message: Option<String>,
}

pub async fn execute_rpa_task(
    app_handle: &AppHandle,
    task_id: &str,
    script_code: &str,
    metadata: serde_json::Value,
) -> Result<serde_json::Value, Box<dyn std::error::Error + Send + Sync>> {
    // 1. Resolve Python executable path from App resources folder
    let mut py_path = app_handle.path().resource_dir()
        .map_err(|e| format!("Failed to get resource dir: {:?}", e))?;
    
    // In dev mode, Python might be in a sidecar folder, in release it's bundled in resources
    #[cfg(target_os = "windows")]
    py_path.push("bin/python.exe");
    #[cfg(not(target_os = "windows"))]
    py_path.push("bin/python3");

    // Fallback to system python3 if local sidecar binary not found (for easy development/testing)
    let final_exec = if py_path.exists() {
        py_path
    } else {
        PathBuf::from("python3")
    };

    // 2. Spawn Python process with piped Stdin, Stdout, Stderr
    let mut child = TokioCommand::new(final_exec)
        .arg("-c")
        // Standard loader script that reads first line as metadata JSON, then execs the remaining source code
        .arg("import sys, json; meta = json.loads(sys.stdin.readline()); code = sys.stdin.read(); exec(code, {'task': meta})")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;

    let mut stdin = child.stdin.take().ok_or("Failed to open stdin pipe")?;
    let stdout = child.stdout.take().ok_or("Failed to open stdout pipe")?;
    let stderr = child.stderr.take().ok_or("Failed to open stderr pipe")?;

    // 3. Write task metadata (JSON) on the first line
    let meta_str = serde_json::to_string(&metadata)? + "\n";
    stdin.write_all(meta_str.as_bytes()).await?;

    // 4. Write script code and close stdin to signal EOF and begin execution
    stdin.write_all(script_code.as_bytes()).await?;
    stdin.flush().await?;
    drop(stdin); // Closes stdin

    // 5. Read stdout logs in real-time and broadcast to the frontend
    let app_handle_clone = app_handle.clone();
    let task_id_str = task_id.to_string();
    
    let stdout_reader_task = tokio::spawn(async move {
        let mut reader = BufReader::new(stdout).lines();
        let mut final_result = serde_json::Value::Null;
        
        while let Ok(Some(line)) = reader.next_line().await {
            // Attempt to parse line as Progress JSON
            if let Ok(progress_data) = serde_json::from_str::<serde_json::Value>(&line) {
                // If it is progress, broadcast it as a Tauri event
                let status = progress_data.get("status").and_then(|v| v.as_str()).unwrap_or("running");
                let percent = progress_data.get("percent").and_then(|v| v.as_u64()).map(|v| v as u32);
                let message = progress_data.get("message").and_then(|v| v.as_str()).map(|v| v.to_string());
                
                let event_payload = TaskProgress {
                    task_id: task_id_str.clone(),
                    status: status.to_string(),
                    percent,
                    message,
                };
                
                let _ = app_handle_clone.emit("publish-progress", event_payload);
                
                // If result returned, store it
                if status == "success" {
                    final_result = progress_data;
                }
            } else {
                // Otherwise broadcast as raw text log line
                let event_payload = TaskProgress {
                    task_id: task_id_str.clone(),
                    status: "running".to_string(),
                    percent: None,
                    message: Some(line.to_string()),
                };
                let _ = app_handle_clone.emit("publish-progress", event_payload);
            }
        }
        final_result
    });

    // 6. Monitor stderr for errors
    let task_id_owned = task_id.to_string();
    let stderr_reader_task = tokio::spawn(async move {
        let mut reader = BufReader::new(stderr).lines();
        let mut error_logs = String::new();
        while let Ok(Some(line)) = reader.next_line().await {
            error_logs.push_str(&line);
            error_logs.push('\n');
            eprintln!("[Sidecar Error - {}] {}", task_id_owned, line);
        }
        error_logs
    });

    // 7. Wait for execution completion
    let status = child.wait().await?;
    let stdout_result = stdout_reader_task.await.unwrap_or(serde_json::Value::Null);
    let stderr_result = stderr_reader_task.await.unwrap_or_default();

    if status.success() {
        Ok(stdout_result)
    } else {
        Err(format!(
            "Sidecar execution failed with exit code: {:?}\nError output:\n{}",
            status.code(),
            stderr_result
        ).into())
    }
}

pub async fn run_python_script(
    app_handle: &AppHandle,
    script_code: &str,
    args: &[&str],
) -> Result<String, Box<dyn std::error::Error + Send + Sync>> {
    let mut py_path = app_handle.path().resource_dir()
        .map_err(|e| format!("Failed to get resource dir: {:?}", e))?;
    
    #[cfg(target_os = "windows")]
    py_path.push("bin/python.exe");
    #[cfg(not(target_os = "windows"))]
    py_path.push("bin/python3");

    let final_exec = if py_path.exists() {
        py_path
    } else {
        PathBuf::from("python3")
    };

    let mut child = TokioCommand::new(final_exec)
        .arg("-c")
        .arg("import sys; code = sys.stdin.read(); exec(code)")
        .args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;

    let mut stdin = child.stdin.take().ok_or("Failed to open stdin")?;
    stdin.write_all(script_code.as_bytes()).await?;
    stdin.flush().await?;
    drop(stdin);

    let output = child.wait_with_output().await?;
    if output.status.success() {
        Ok(String::from_utf8(output.stdout)?)
    } else {
        let err_msg = String::from_utf8(output.stderr)?;
        Err(format!("Python execution failed: {}", err_msg).into())
    }
}

