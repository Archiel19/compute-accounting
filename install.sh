#!/bin/bash
set -e

MODE="${1:-}"
case "$MODE" in
    wrapper|agent) ;;
    *)
        echo "Usage: $0 <wrapper|agent>" >&2
        echo "  wrapper: install the sbatch wrapper on your cluster account" >&2
        echo "  agent:   install the sbatch-tags skill on the terminal running your agent" >&2
        exit 2
        ;;
esac

TARGET_PATH="$HOME/.local/bin/sbatch"
ENV_DIR="$HOME/.config/compute-accounting"
ENV_SCRIPT="$ENV_DIR/env.sh"
WRAPPER_URL="https://raw.githubusercontent.com/Archiel19/compute-accounting/agent_skill/sbatch_wrapper.py"
SKILL_URL="https://raw.githubusercontent.com/Archiel19/compute-accounting/agent_skill/SKILL.md"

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
    local path="$1"

    mkdir -p "$(dirname "$path")"
    if [ -f "$path" ] && grep -qF "$SOURCE_LINE" "$path"; then
        return 0
    fi
    if [ -s "$path" ] && [ -n "$(tail -c 1 "$path")" ]; then
        printf '\n' >> "$path"
    fi
    printf '%s\n' \
        "# >>> compute-accounting sbatch wrapper >>>" \
        "$SOURCE_LINE" \
        "# <<< compute-accounting sbatch wrapper <<<" >> "$path"
}

install_wrapper() {
    echo "=== Sbatch Wrapper Installer (cluster) ==="
    echo "[INFO] Downloading wrapper..."
    fetch "$WRAPPER_URL" "$TARGET_PATH" u=rwx,go=rx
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
    chmod u=rw,go=r "$ENV_SCRIPT"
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
    local dest="$HOME/.agents/skills/sbatch-tags/SKILL.md"
    fetch "$SKILL_URL" "$dest" u=rw,go=r
    echo "[INFO] Saved agent skill to $dest"
    if [ -d "$HOME/.claude" ] || command -v claude >/dev/null 2>&1; then
        local dest="$HOME/.claude/skills/sbatch-tags/SKILL.md"
        fetch "$SKILL_URL" "$dest" u=rw,go=r
        echo "[INFO] Saved agent skill to $dest"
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
