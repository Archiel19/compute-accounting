#!/bin/bash
set -e

MODE="${1:-}"
case "$MODE" in
    wrapper|agent) ;;
    *)
        echo "Usage: $0 <wrapper|agent>" >&2
        echo "  wrapper: uninstall the sbatch wrapper from your cluster account" >&2
        echo "  agent:   uninstall the sbatch-tags skill from the terminal running your agent" >&2
        exit 2
        ;;
esac

TARGET_PATH="$HOME/.local/bin/sbatch"
ENV_DIR="$HOME/.config/compute-accounting"
ENV_SCRIPT="$ENV_DIR/env.sh"
SOURCE_LINE='. "$HOME/.config/compute-accounting/env.sh"'

remove_source_blocks() {
    local path tmp
    for path in "$@"; do
        [ -f "$path" ] || continue
        grep -qF "$SOURCE_LINE" "$path" || continue
        tmp="$(mktemp)"
        grep -vxF \
            -e "# >>> compute-accounting sbatch wrapper >>>" \
            -e "$SOURCE_LINE" \
            -e "# <<< compute-accounting sbatch wrapper <<<" \
            "$path" > "$tmp" || true
        if grep -q '[^[:space:]]' "$tmp"; then
            cat "$tmp" > "$path"
            echo "[INFO] Removed env script sourcing from $path"
        else
            rm -f "$path"
            echo "[INFO] Removed $path (only contained compute-accounting setup)"
        fi
        rm -f "$tmp"
    done
}

if [ "$MODE" = "wrapper" ]; then
    echo "=== Sbatch Wrapper Uninstaller (cluster) ==="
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
    echo "=== Agent Skill Uninstaller ==="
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
