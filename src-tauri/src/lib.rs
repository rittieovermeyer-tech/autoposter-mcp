pub mod db;
pub mod encryption;
pub mod sidecar;
pub mod scheduler;
pub mod mcp;
pub mod commands;

use tauri::Manager;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            let app_handle = app.handle().clone();
            
            // Run async DB initialization and setup background loops
            tauri::async_runtime::block_on(async move {
                match db::init_db(&app_handle).await {
                    Ok(pool) => {
                        println!("[Setup] SQLite database successfully initialized and migrated.");
                        
                        // Manage the database pool in Tauri state
                        app_handle.manage(pool.clone());
                        
                        // Start the sequential task scheduler loop
                        scheduler::start_scheduler(pool.clone(), app_handle.clone()).await;
                        
                        // Start the local Axum MCP SSE loopback server (Port 3015)
                        mcp::start_mcp_server(pool, app_handle).await;
                    }
                    Err(e) => {
                        eprintln!("[Setup Error] Failed to initialize SQLite database: {:?}", e);
                    }
                }
            });
            
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::start_chrome_debug,
            commands::save_draft,
            commands::list_drafts,
            commands::bind_account,
            commands::list_accounts,
            commands::trigger_publish,
            commands::list_tasks,
            commands::activate_license,
            commands::extract_cookie_via_cdp,
            commands::delete_draft,
            commands::delete_account,
            commands::select_media_files,
            commands::cancel_scheduled_task,
            commands::list_scheduled_tasks,
            commands::get_publish_stats,
            commands::batch_delete_drafts,
            commands::duplicate_draft,
            commands::submit_feedback
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
