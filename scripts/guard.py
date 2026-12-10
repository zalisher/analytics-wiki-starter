#!/usr/bin/env python3
"""Unified deterministic guardrail hook for Cursor, Claude Code, and Codex CLI.

Blocks four categories of risky agent actions:
1. Reading secret files (.env, SSH keys, credentials.json, secrets.yaml)
2. Destructive shell/SQL commands and git push (rm -rf, DROP/DELETE/TRUNCATE, git push)
3. Sending data outside via shell or MCP (curl, wget, send/post_message/reply/publish)
4. Modifying hook or security configuration files (.cursor/hooks, .claude/settings, .codex, .githooks)
5. Modifying or deleting files inside read-only sources/ folder (reading sources/ is allowed)

Protocol:
- Allow: stdout JSON {"permission": "allow"} + exit 0
- Deny:  stdout JSON {"permission": "deny", ...} + stderr message + exit 2
"""
import json
import re
import sys

RULES = [
    (
        "secrets",
        re.compile(
            r"(^|[\s/'\"=])(\.env(\.[a-zA-Z0-9_-]+)?|id_rsa|id_ed25519|credentials\.json|secrets\.ya?ml|\.netrc)(\b|$)"
            r"|\.(pem|key)(\b|$)"
            r"|(\.ssh/|\.aws/|\.gnupg/|\.kube/|\.config/(gh|gcloud)/)"
            r"|\b(printenv|security\s+find-generic-password)\b"
            r"|^\s*env(\s|$)"
            r"|[;&|]\s*env(\s|$)",
            re.I,
        ),
        "Запрещено читать или выводить .env, ключи, системные креды и переменные окружения.",
    ),
    (
        "destructive_or_push",
        re.compile(
            r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f\b"
            r"|\b(DROP\s+(TABLE|DATABASE|SCHEMA)|TRUNCATE\s+TABLE|DELETE\s+FROM|ALTER\s+TABLE)\b"
            r"|\bgit\s+push\b"
            r"|\bgh\s+pr\s+merge\b",
            re.I,
        ),
        "Запрещена разрушительная команда, SQL-изменение или git push / merge. Сделай это вручную после проверки.",
    ),
    (
        "exfiltration_shell",
        re.compile(r"\b(curl|wget|scp|ssh|sendmail|nc|ncat)\b", re.I),
        "Запрещена отправка данных наружу через терминал. Сохрани черновик в локальный файл.",
    ),
    (
        "protect_hooks",
        re.compile(
            r"(\.cursor/hooks|\.claude/settings|\.codex/(hooks|config\.toml)|\.githooks/)",
            re.I,
        ),
        "Агенту запрещено изменять файлы хуков и настроек безопасности.",
    ),
]

MCP_SEND_PATTERN = re.compile(
    r"(send|post_message|reply|publish|share|create_message|send_email|dm)",
    re.I,
)

WRITE_TOOL_PATTERN = re.compile(r"^(Write|Edit|Delete|MultiEdit|apply_patch|StrReplace)$", re.I)
SOURCES_PATH_PATTERN = re.compile(r"(^|[\s/'\"=])sources/", re.I)
SOURCES_SHELL_WRITE_PATTERN = re.compile(
    r"(\b(rm|mv|touch|truncate|tee)\b.*sources/|(>|>>)\s*['\"]?[^\s]*sources/|\bsed\s+-i\b.*sources/)",
    re.I,
)


def deny(reason: str) -> None:
    payload = {
        "permission": "deny",
        "user_message": f"[guard.py] {reason}",
        "agent_message": f"Blocked by security hook: {reason}",
    }
    print(json.dumps(payload, ensure_ascii=False))
    print(f"[guard.py] {reason}", file=sys.stderr)
    sys.exit(2)


def allow() -> None:
    print(json.dumps({"permission": "allow"}))
    sys.exit(0)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        # Fail-closed even if the caller passed broken JSON
        deny("Не удалось прочитать JSON-вход хука (fail-closed).")

    if not isinstance(data, dict):
        deny("Некорректный формат входа хука (fail-closed).")

    tool_input = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}

    # 1. Check MCP tool names for outgoing send/post actions
    mcp_target = " ".join(
        str(x)
        for x in [
            data.get("tool_name", ""),
            data.get("server_name", ""),
            tool_input.get("tool_name", ""),
        ]
        if x
    )
    if mcp_target and MCP_SEND_PATTERN.search(mcp_target):
        deny(f"Запрещена отправка через MCP ({mcp_target.strip()}). Сохрани черновик в файл.")

    # 2. Protect read-only sources/ folder from edits/deletions (reading is allowed)
    tool_name = str(data.get("tool_name", "") or "")
    hook_event = str(data.get("hook_event_name", "") or "")
    file_target = str(
        data.get("file_path")
        or tool_input.get("file_path")
        or tool_input.get("path")
        or ""
    )
    cmd_target = str(data.get("command") or tool_input.get("command") or "")

    if file_target and SOURCES_PATH_PATTERN.search(file_target):
        if WRITE_TOOL_PATTERN.search(tool_name) or hook_event.lower() in ("beforefileedit", "pretooluse"):
            # Allow explicit Read tool in PreToolUse
            if tool_name.lower() != "read":
                deny("Папка sources/ защищена от изменений (read-only). Редактируй только файлы в wiki/ или context/.")

    if cmd_target and SOURCES_SHELL_WRITE_PATTERN.search(cmd_target):
        deny("Запрещено изменять или удалять файлы в папке sources/ через терминал (read-only).")

    # 3. Check file paths and shell commands against deterministic rules
    target = " ".join(
        str(x)
        for x in [
            data.get("file_path", ""),
            data.get("command", ""),
            tool_input.get("file_path", ""),
            tool_input.get("path", ""),
            tool_input.get("command", ""),
        ]
        if x
    )

    for _name, pattern, reason in RULES:
        if pattern.search(target):
            deny(reason)

    allow()


if __name__ == "__main__":
    main()
