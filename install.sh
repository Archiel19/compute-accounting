#!/bin/bash
set -e

MODE="${1:-}"
case "$MODE" in
    wrapper|agent) ;;
    *)
        echo "Usage: $0 <wrapper|agent>" >&2
        echo "  wrapper: install the sbatch wrapper on the cluster account" >&2
        echo "  agent:   install the sbatch-tags skill on the terminal running your agent" >&2
        exit 2
        ;;
esac

TARGET_PATH="$HOME/.local/bin/sbatch"
ENV_DIR="$HOME/.config/compute-accounting"
ENV_SCRIPT="$ENV_DIR/env.sh"
WRAPPER_URL="https://raw.githubusercontent.com/Archiel19/compute-accounting/main/sbatch_wrapper.py"
SKILL_URL="https://raw.githubusercontent.com/Archiel19/compute-accounting/main/SKILL.md"

BLOCK_START="# >>> compute-accounting sbatch wrapper >>>"
BLOCK_END="# <<< compute-accounting sbatch wrapper <<<"
SOURCE_LINE='. "$HOME/.config/compute-accounting/env.sh"'

fetch() {
    local url="$1" dest="$2" mode="$3" tmp
    tmp=$(mktemp)
    if ! curl -fsSL "$url" -o "$tmp"; then
        rm -f "$tmp"
        echo "[ERROR] Failed to download $url" >&2
        exit 1
    fi
    chmod "$mode" "$tmp"
    mkdir -p "$(dirname "$dest")"
    mv "$tmp" "$dest"
}

add_source_block() {
    python3 - "$1" "$BLOCK_START" "$BLOCK_END" "$SOURCE_LINE" <<'PY'
import os, re, sys

path, start, end, source_line = sys.argv[1:5]
block = f"{start}\n{source_line}\n{end}\n"
if not os.path.exists(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(block)
    sys.exit()
content = open(path).read()
pattern = re.compile(
    r"(?m)^[ \t]*" + re.escape(start) + r"[ \t]*\n(?:.*\n)*?[ \t]*"
    + re.escape(end) + r"[ \t]*(?:\n|$)"
)
if pattern.search(content):
    content = pattern.sub(block, content, count=1)
elif any(
    "compute-accounting/env.sh" in line
    and line.strip().startswith((". ", "source "))
    for line in content.splitlines()
):
    sys.exit()
else:
    if content and not content.endswith("\n"):
        content += "\n"
    content += block
open(path, "w").write(content)
PY
}

install_skill() {
    local dest="$1/sbatch-tags/SKILL.md"
    fetch "$SKILL_URL" "$dest" 644
    echo "[INFO] Saved agent skill to $dest"
}

install_wrapper() {
    echo "=== Sbatch Wrapper Installer (cluster) ==="
    echo "[INFO] Downloading wrapper..."
    fetch "$WRAPPER_URL" "$TARGET_PATH" 755
    echo "[INFO] Saved wrapper to $TARGET_PATH"

    echo "[INFO] Creating $ENV_SCRIPT..."
    mkdir -p "$ENV_DIR"
    cat > "$ENV_SCRIPT" << 'EOF'
#!/bin/sh
# Put ~/.local/bin first so the sbatch wrapper shadows system sbatch.
case ":${PATH}:" in
    ":$HOME/.local/bin:"*) ;;
    *) PATH="$HOME/.local/bin:$PATH"; export PATH ;;
esac
# Make non-interactive bash children load this file as well.
if [ -z "${BASH_ENV:-}" ]; then
    BASH_ENV="$HOME/.config/compute-accounting/env.sh"
    export BASH_ENV
fi
# Make interactive POSIX sh children load this file as well.
if [ -z "${ENV:-}" ]; then
    ENV="$HOME/.config/compute-accounting/env.sh"
    export ENV
fi
EOF
    chmod 644 "$ENV_SCRIPT"
    echo "[INFO] Saved env script to $ENV_SCRIPT"

    echo "[INFO] Updating shell configuration files..."
    if command -v bash >/dev/null 2>&1; then
        add_source_block "$HOME/.bashrc"
        [ -f "$HOME/.bash_profile" ] && add_source_block "$HOME/.bash_profile"
        [ -f "$HOME/.bash_login" ] && add_source_block "$HOME/.bash_login"
    fi
    if command -v zsh >/dev/null 2>&1; then
        add_source_block "$HOME/.zshenv"
        if [ -n "${ZDOTDIR:-}" ] && [ "$ZDOTDIR" != "$HOME" ]; then
            add_source_block "$ZDOTDIR/.zshenv"
        fi
    fi
    add_source_block "$HOME/.profile"

    local resolved
    resolved="$(. "$ENV_SCRIPT"; command -v sbatch || true)"
    if [ "$resolved" != "$TARGET_PATH" ]; then
        echo "[WARNING] 'sbatch' resolves to '${resolved:-nothing}', not $TARGET_PATH" >&2
    else
        echo "[INFO] Verified sbatch resolves to wrapper: $TARGET_PATH"
    fi
}

install_agent() {
    echo "=== Agent Skill Installer ==="
    echo "[INFO] Installing sbatch-tags agent skill..."
    install_skill "$HOME/.agents/skills"
    if [ -d "$HOME/.claude" ] || command -v claude >/dev/null 2>&1; then
        install_skill "$HOME/.claude/skills"
    fi
}

if [ "$MODE" = "wrapper" ]; then
    install_wrapper
else
    install_agent
fi

echo "================================="
echo "[DONE] Installation complete!"
if [ "$MODE" = "wrapper" ]; then
    echo
    echo "[IMPORTANT] Restart shells/sessions or load the new PATH in the current shell:"
    echo "  . \"\$HOME/.config/compute-accounting/env.sh\""
    echo "  Verify with: command -v sbatch (must resolve to $TARGET_PATH)"
else
    echo "  Restart existing agent sessions to pick up the global sbatch-tags skill."
fi
echo "================================="
