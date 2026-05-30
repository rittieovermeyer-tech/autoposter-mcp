#!/bin/bash
set -e

PROJECT_ROOT="/Users/tommy/.gemini/antigravity/scratch/ate-lite"
cd "$PROJECT_ROOT"

echo "=== 1. Building Tauri Application ==="
CI=true npm run tauri build

echo "=== 2. Setting up DMG Staging Folder ==="
STAGING_DIR="src-tauri/target/release/bundle/dmg_staging"
rm -rf "$STAGING_DIR"
mkdir -p "$STAGING_DIR"

echo "Copying autoposter-mcp.app to staging..."
cp -R "src-tauri/target/release/bundle/macos/autoposter-mcp.app" "$STAGING_DIR/"

echo "Copying MCP bridge script and documentation to staging..."
cp "scripts/mcp_bridge.cjs" "$STAGING_DIR/"
cp "docs/mcp_integration.md" "$STAGING_DIR/"

echo "Creating README_macOS_已损坏修复说明.txt..."
cat << 'EOF' > "$STAGING_DIR/README_macOS_已损坏修复说明.txt"
⚠️ macOS 用户首次打开提示“已损坏”？ 这是由于 macOS 对未签名软件的安全拦截。请打开终端（Terminal）执行以下命令即可正常运行：


xattr -cr /Applications/autoposter-mcp.app
EOF

echo "=== 3. Packaging custom DMG file ==="
# Output paths:
VERSIONED_DMG="src-tauri/target/release/bundle/dmg/autoposter-mcp_1.0.1_aarch64.dmg"
GENERIC_DMG="src-tauri/target/release/bundle/dmg/autoposter-mcp.dmg"

# Delete existing DMGs if they exist
rm -f "$VERSIONED_DMG"
rm -f "$GENERIC_DMG"

echo "Running bundle_dmg.sh..."
src-tauri/target/release/bundle/dmg/bundle_dmg.sh \
  --volname "autoposter-mcp" \
  --volicon "src-tauri/target/release/bundle/dmg/icon.icns" \
  --app-drop-link 380 205 \
  --skip-jenkins \
  "$VERSIONED_DMG" \
  "$STAGING_DIR"

echo "Copying to generic name..."
cp "$VERSIONED_DMG" "$GENERIC_DMG"

echo "=== 4. Verifying DMG file contents ==="
MOUNT_POINT=$(hdiutil attach -nobrowse -noverify -noautoopen "$GENERIC_DMG" | grep "/Volumes/" | awk -F'\t' '{print $NF}' | xargs)
echo "Mounted at: $MOUNT_POINT"

echo "Files in DMG:"
ls -la "$MOUNT_POINT"

echo "Unmounting DMG..."
hdiutil detach "$MOUNT_POINT"

echo "=== DMG repackaging completed successfully! ==="
