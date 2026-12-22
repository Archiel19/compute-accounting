#!/bin/bash
set -e

MODE="${1:-}"
case "$MODE" in
    wrapper|agent) ;;
    *)
        echo "Usage: $0 <wrapper|agent>" >&2
        echo "  wrapper: uninstall the sbatch wrapper from the cluster account" >&2
        echo "  agent:   uninstall the sbatch-tags skill from the terminal running your agent" >&2
        exit 2
        ;;
esac

TARGET_PATH="$HOME/.local/bin/sbatch"
ENV_DIR="$HOME/.config/compute-accounting"
ENV_SCRIPT="$ENV_DIR/env.sh"
BLOCK_START="# >>> compute-accounting sbatch wrapper >>>"
BLOCK_END="# <<< compute-accounting sbatch wrapper <<<"

remove_source_blocks() {
    python3 - "$BLOCK_START" "$BLOCK_END" "$@" <<'PY'
import os, re, sys

start, end = sys.argv[1:3]
pattern = re.compile(
    r"(?m)^[ \t]*" + re.escape(start) + r"[ \t]*\n(?:.*\n)*?[ \t]*"
    + re.escape(end) + r"[ \t]*(?:\n|$)"
)
for path in sys.argv[3:]:
    if not os.path.isfile(path):
        continue
    content = open(path).read()
    new_content = pattern.sub("", content, count=1)
    if new_content == content:
        continue
    if not new_content.strip():
        os.remove(path)
        print(f"[INFO] Removed {path} (only contained compute-accounting setup)")
    else:
        open(path, "w").write(new_content)
        print(f"[INFO] Removed env script sourcing from {path}")
PY
}

if [ "$MODE" = "wrapper" ]; then
    echo "=== Sbatch Wrapper Uninstaller (cluster account) ==="
    rm -f "$TARGET_PATH" "$ENV_SCRIPT"
    rmdir "$ENV_DIR" 2>/dev/null || true

    remove_source_blocks \
        "$HOME/.bashrc" \
        "$HOME/.bash_profile" \
        "$HOME/.bash_login" \
        "$HOME/.zshenv" \
        "${ZDOTDIR:-$HOME}/.zshenv" \
        "$HOME/.profile"
else
    echo "=== Agent Skill Uninstaller (local terminal) ==="
    for skill_dir in \
        "$HOME/.agents/skills/sbatch-tags" \
        "$HOME/.claude/skills/sbatch-tags"
    do
        rm -f "$skill_dir/SKILL.md"
        rmdir "$skill_dir" 2>/dev/null || true
        rmdir "$(dirname "$skill_dir")" 2>/dev/null || true
    done
    rmdir "$HOME/.agents" 2>/dev/null || true
fi

echo "================================="
echo "[DONE] Uninstallation complete!"
