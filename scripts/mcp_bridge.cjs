#!/usr/bin/env node

/**
 * Model Context Protocol (MCP) Stdio-to-SSE Bridge for ATE Lite.
 *
 * This script runs locally as a bridge. It reads JSON-RPC messages from stdin (from Claude Desktop/Cursor),
 * forwards them via HTTP POST to the running ATE Lite app, and streams SSE notifications from the app back to stdout.
 *
 * Usage for Claude Desktop/Cursor config:
 * {
 *   "mcpServers": {
 *     "ate-lite": {
 *       "command": "node",
 *       "args": ["/Users/tommy/.gemini/antigravity/scratch/ate-lite/scripts/mcp_bridge.cjs"]
 *     }
 *   }
 * }
 */

const http = require('http');
const readline = require('readline');

const SSE_URL = 'http://127.0.0.1:3015/mcp/sse';
const MSG_URL = 'http://127.0.0.1:3015/mcp/message';

console.error('[MCP Bridge] Starting Stdio-to-SSE Bridge...');

// Initialize reading from Stdio (Claude Desktop or Cursor stdin)
const rl = readline.createInterface({
  input: process.stdin,
  output: process.stdout,
  terminal: false
});

// Exit process when Stdio stream is closed
rl.on('close', () => {
  console.error('[MCP Bridge] Stdin closed, exiting.');
  process.exit(0);
});

// Stdin Reader
rl.on('line', (line) => {
  if (!line.trim()) return;
  
  try {
    const payload = JSON.parse(line);
    
    // Forward JSON-RPC request to ATE Lite Axum server via POST
    const req = http.request(MSG_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      }
    }, (res) => {
      let body = '';
      res.on('data', chunk => { body += chunk; });
      res.on('end', () => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          // Output the server's JSON-RPC response back to stdout
          console.log(body.trim());
        } else {
          sendErrorResponse(payload.id, -32603, `ATE Lite returned HTTP status ${res.statusCode}: ${body}`);
        }
      });
    });
    
    req.on('error', (err) => {
      console.error(`[MCP Bridge Error] Failed to contact ATE Lite app: ${err.message}`);
      sendErrorResponse(
        payload.id,
        -32603,
        `ATE Lite application is not running or port 3015 is blocked. Please launch the ATE Lite app.`
      );
    });
    
    req.write(line);
    req.end();
  } catch (e) {
    console.error('[MCP Bridge Error] Stdin JSON parse failed:', e.message);
  }
});

function sendErrorResponse(id, code, message) {
  if (id === null || id === undefined) return;
  console.log(JSON.stringify({
    jsonrpc: '2.0',
    error: { code, message },
    id: id
  }));
}

// Connect to SSE Endpoint to stream notifications/events
let sseConnectionActive = false;
function connectSSE() {
  if (sseConnectionActive) return;
  
  console.error(`[MCP Bridge] Connecting to SSE event stream: ${SSE_URL}`);
  
  const req = http.request(SSE_URL, {
    method: 'GET',
    headers: {
      'Accept': 'text/event-stream'
    }
  }, (res) => {
    sseConnectionActive = true;
    console.error('[MCP Bridge] SSE connection established.');
    
    let buffer = '';
    res.on('data', (chunk) => {
      buffer += chunk.toString();
      const lines = buffer.split('\n');
      buffer = lines.pop(); // Keep partial line
      
      for (const line of lines) {
        const trimmed = line.trim();
        if (trimmed.startsWith('data:')) {
          const dataContent = trimmed.slice(5).trim();
          try {
            const eventObj = JSON.parse(dataContent);
            // If it is a JSON-RPC notification/request, pipe to stdout
            if (eventObj.jsonrpc || eventObj.method) {
              console.log(JSON.stringify(eventObj));
            }
          } catch (err) {
            // Ignore non-JSON metadata or SSE endpoint setup values
          }
        }
      }
    });
    
    res.on('end', () => {
      console.error('[MCP Bridge] SSE connection closed. Reconnecting in 3 seconds...');
      sseConnectionActive = false;
      setTimeout(connectSSE, 3000);
    });
  });
  
  req.on('error', (err) => {
    console.error(`[MCP Bridge] SSE connection failed: ${err.message}. Retrying in 5 seconds...`);
    sseConnectionActive = false;
    setTimeout(connectSSE, 5000);
  });
  
  req.end();
}

// Start SSE connection loop
connectSSE();
