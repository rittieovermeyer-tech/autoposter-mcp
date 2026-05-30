#!/bin/bash
# ATE Lite Sidecar Setup Script - Local Venv Pivot
# Creates a virtual environment using system python3 and installs pip dependencies

set -e

PROJECT_DIR="/Users/tommy/.gemini/antigravity/scratch/ate-lite"
BIN_DIR="$PROJECT_DIR/src-tauri/bin"

echo "=== ATE Lite Sidecar Setup (Local Venv Pivot) ==="
mkdir -p "$BIN_DIR"

# 1. Check system python3
if ! command -v python3 &> /dev/null; then
    echo "Error: python3 is not installed on this system."
    exit 1
fi

SYSTEM_PYTHON=$(which python3)
echo "Using system python3: $SYSTEM_PYTHON"

# 2. Create virtual environment
echo "Creating virtual environment at $BIN_DIR/venv..."
rm -rf "$BIN_DIR/venv"
python3 -m venv "$BIN_DIR/venv"

# 3. Create wrapper script in src-tauri/bin (to ensure virtual env is activated)
echo "Creating python3 execution wrapper..."
EXEC_PATH="$BIN_DIR/python3"
rm -f "$EXEC_PATH"

cat << 'EOF' > "$EXEC_PATH"
#!/bin/bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
exec "$DIR/venv/bin/python3" "$@"
EOF

chmod +x "$EXEC_PATH"

# Verify execution
echo "Verifying local Python sidecar version and environment..."
"$EXEC_PATH" --version
"$EXEC_PATH" -c "import sys; print('Running Python from:', sys.executable)"

# 4. Install PIP dependencies using mirror for speed
echo "Installing pip dependencies (playwright, pycryptodome, httpx)..."
# Upgrade pip first
"$BIN_DIR/venv/bin/pip" install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple

# Install requirements
"$BIN_DIR/venv/bin/pip" install playwright pycryptodome httpx -i https://pypi.tuna.tsinghua.edu.cn/simple

echo "=== Python Standalone Sidecar setup completed successfully! ==="
echo "Path: $EXEC_PATH"
