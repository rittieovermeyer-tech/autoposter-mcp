# ATE Lite Model Context Protocol (MCP) Integration Guide

ATE Lite includes a built-in **Model Context Protocol (MCP)** server. This allows external AI coding assistants and agents (such as **Claude Desktop**, **Cursor**, and **Windsurf**) to programmatically interact with ATE Lite to query accounts, fetch status, and schedule publications.

---

## 1. Exposed Tools

The ATE Lite MCP server exposes the following tools:

### `list_linked_accounts`
Lists all social media accounts currently linked to ATE Lite on this machine.
* **Arguments**: None
* **Returns**: A JSON array of accounts containing `account_id`, `platform_id` (e.g. `xhs`, `weibo`), `account_name`, and `status` (`online` or `offline`).

### `publish_content`
Schedules content (text, tags, images, or videos) to be published on one or more accounts.
* **Arguments**:
  * `account_ids` (array of strings, **Required**): List of target account UUIDs. Must be a standard JSON array (e.g. `["uuid-1", "uuid-2"]`), NOT a comma-separated string.
  * `title` (string, **Required**): Title of the post.
  * `content` (string, **Required**): Main body text.
  * `tags` (array of strings, optional): List of topics/hashtags. Must be a standard JSON array (e.g. `["tag1", "tag2"]`).
  * `media_files` (array of strings, optional): List of absolute paths to local media files. Must be a standard JSON array of strings.
* **Returns**: Status message with the created draft ID and scheduled task IDs.

### `get_system_status`
Retrieves ATE Lite status, active license tier, linked account counts, scheduler status (`busy` / `idle`), and active queue metrics.
* **Arguments**: None
* **Returns**: JSON object with fields:
  * `mcp_server` (string)
  * `license_tier` (string)
  * `linked_accounts_count` (int)
  * `running_tasks_count` (int): Number of actively executing publications.
  * `pending_tasks_count` (int): Number of tasks waiting in the scheduler queue.
  * `scheduler_status` (string: `idle` or `busy`)
  * `daily_publish_limit` (int)

### `get_publish_status`
Queries the real-time status of a scheduled publish task.
* **Arguments**:
  * `task_id` (string, **Required**): The task UUID returned by `publish_content`.
* **Returns**: JSON object with fields:
  * `task_id` (string)
  * `draft_id` (string)
  * `platform` (string)
  * `account_name` (string)
  * `status` (string: `pending`, `running`, `success`, or `failed`)
  * `publish_url` (string, optional): The final URL of the post if published successfully.
  * `post_id` (string, optional): Platform post ID.
  * `error_message` (string, optional): Failure reason if the status is `failed`.
  * `run_at` (string, optional): Execution timestamp.
  * `completed_at` (string, optional): Completion timestamp.


---

## 2. Integration Setup

Most agent clients (like Claude Desktop) connect to MCP servers using **Stdio transport**. Since ATE Lite runs a local **SSE (Server-Sent Events) server** internally on port `3015`, we use a lightweight, zero-dependency Node.js bridge to translate bidirectional messages.

> [!IMPORTANT]
> ATE Lite **must be running** in the background for the MCP tools to function.

### A. Claude Desktop Integration

1. Open your Claude Desktop configuration file `claude_desktop_config.json`.
   * **macOS**: `~/Library/Application Support/Claude/claude_desktop_config.json`
   * **Windows**: `%APPDATA%\Claude\claude_desktop_config.json`

2. Add `ate-lite` to the `mcpServers` configuration:

```json
{
  "mcpServers": {
    "ate-lite": {
      "command": "node",
      "args": [
        "/Users/YOUR_USERNAME/.gemini/antigravity/scratch/ate-lite/scripts/mcp_bridge.js"
      ]
    }
  }
}
```
*(Replace `/Users/YOUR_USERNAME/.gemini/antigravity/scratch/ate-lite/scripts/mcp_bridge.js` with the absolute path to the bridge script on your system.)*

3. **Restart Claude Desktop**. You should see the hammer/tools icon, indicating the `list_linked_accounts`, `publish_content`, and `get_system_status` tools are active.

---

### B. Cursor Integration

1. Open Cursor and navigate to **Settings** -> **Features** -> **MCP**.
2. Click **+ Add New MCP Server**.
3. Fill in the parameters:
   * **Name**: `ate-lite`
   * **Type**: `stdio`
   * **Command**: `node /Users/YOUR_USERNAME/.gemini/antigravity/scratch/ate-lite/scripts/mcp_bridge.js`
4. Click **Save**.

---

## 3. Example Agent Prompt

Once configured, you can prompt your AI agent like this:
> *"Query my active ATE Lite accounts and schedule a test post titled 'Hello World' saying 'This is a post from my agent!' on my Xiaohongshu channel."*
