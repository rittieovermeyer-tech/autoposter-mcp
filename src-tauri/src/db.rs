use std::fs;
use std::path::PathBuf;
use sqlx::{sqlite::SqliteConnectOptions, SqlitePool};
use tauri::AppHandle;
use tauri::Manager;

pub async fn init_db(app_handle: &AppHandle) -> Result<SqlitePool, Box<dyn std::error::Error>> {
    // Resolve the standard native App Data Directory for ATE Lite
    let mut db_dir = app_handle.path().app_data_dir()?;
    
    // Create the directory if it does not exist
    if !db_dir.exists() {
        fs::create_dir_all(&db_dir)?;
    }
    
    // Define the SQLite database file path
    db_dir.push("ate_lite.db");
    let db_path = db_dir.to_str().ok_or("Invalid database path encoding")?;
    
    let options = SqliteConnectOptions::new()
        .filename(db_path)
        .create_if_missing(true);
        
    let pool = SqlitePool::connect_with(options).await?;
    
    // Execute DDL Migrations
    run_migrations(&pool).await?;
    
    Ok(pool)
}

async fn run_migrations(pool: &SqlitePool) -> Result<(), sqlx::Error> {
    // 1. Create accounts table
    sqlx::query(
        "CREATE TABLE IF NOT EXISTS accounts (
            id TEXT PRIMARY KEY,
            platform_id TEXT NOT NULL,
            platform_name TEXT NOT NULL,
            account_name TEXT NOT NULL,
            avatar_url TEXT,
            encrypted_cookie TEXT NOT NULL,
            status INTEGER DEFAULT 1,
            expires_at DATETIME,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );"
    )
    .execute(pool)
    .await?;

    sqlx::query(
        "CREATE INDEX IF NOT EXISTS idx_accounts_platform ON accounts(platform_id);"
    )
    .execute(pool)
    .await?;

    // 2. Create drafts table
    sqlx::query(
        "CREATE TABLE IF NOT EXISTS drafts (
            id TEXT PRIMARY KEY,
            title TEXT DEFAULT '',
            content TEXT DEFAULT '',
            tags TEXT DEFAULT '[]',
            media_files TEXT DEFAULT '[]',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );"
    )
    .execute(pool)
    .await?;

    // 3. Create publish_tasks table (supporting multi-account task tracking)
    sqlx::query(
        "CREATE TABLE IF NOT EXISTS publish_tasks (
            id TEXT PRIMARY KEY,
            draft_id TEXT NOT NULL,
            account_id TEXT NOT NULL,
            status TEXT NOT NULL,
            publish_url TEXT,
            post_id TEXT,
            error_message TEXT,
            run_at DATETIME,
            completed_at DATETIME,
            FOREIGN KEY (draft_id) REFERENCES drafts(id) ON DELETE CASCADE,
            FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
        );"
    )
    .execute(pool)
    .await?;

    sqlx::query(
        "CREATE INDEX IF NOT EXISTS idx_tasks_status ON publish_tasks(status);"
    )
    .execute(pool)
    .await?;
    
    sqlx::query(
        "CREATE INDEX IF NOT EXISTS idx_tasks_draft ON publish_tasks(draft_id);"
    )
    .execute(pool)
    .await?;

    // 4. Create local_config table
    sqlx::query(
        "CREATE TABLE IF NOT EXISTS local_config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );"
    )
    .execute(pool)
    .await?;

    // Migration v2: Scheduled publishing & analytics support
    // Use raw execute to handle 'column already exists' gracefully
    let _ = sqlx::query("ALTER TABLE publish_tasks ADD COLUMN scheduled_at DATETIME")
        .execute(pool).await;
    let _ = sqlx::query("ALTER TABLE drafts ADD COLUMN category TEXT DEFAULT ''")
        .execute(pool).await;
    let _ = sqlx::query("ALTER TABLE drafts ADD COLUMN status TEXT DEFAULT 'draft'")
        .execute(pool).await;

    // Create publish_stats table for analytics dashboard
    sqlx::query(
        "CREATE TABLE IF NOT EXISTS publish_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            platform_id TEXT NOT NULL,
            account_id TEXT NOT NULL,
            success_count INTEGER DEFAULT 0,
            fail_count INTEGER DEFAULT 0,
            total_duration_ms INTEGER DEFAULT 0,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(date, platform_id, account_id)
        );"
    )
    .execute(pool)
    .await?;

    sqlx::query(
        "CREATE INDEX IF NOT EXISTS idx_stats_date ON publish_stats(date);"
    )
    .execute(pool)
    .await?;

    Ok(())
}
