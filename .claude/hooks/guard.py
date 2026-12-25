#!/usr/bin/env python3
"""PreToolUse guard for Bash. Exit 2 blocks the call; stderr is shown to the agent.
A seatbelt, not a sandbox: pattern matching can be evaded. Keep production
credentials off this machine."""
import json
import re
import sys

RULES = [
    (r"\bgit(\s+(-[cC]\s+\S+|--?[\w-]+(=\S+)?))*\s+(commit|push)\b", "only the human commits and pushes"),
    (r"\brm\s+(-\S+\s+)*(-\w*[rR]|--recursive)", "recursive delete"),
    (r"(?i)\b(drop\s+(table|database|schema)|truncate\s+table)\b", "destructive SQL"),
    (r"\b(terraform|tofu)\s+destroy\b", "infrastructure destroy"),
    (r"(?i)(?=.*\b(migrate|migration|alembic|psql|mysql|mongosh)\b)(?=.*(\bprod\b|\bproduction\b|_PROD\b|\bPROD_))", "database command aimed at production"),
    (r"\.env(?!\.example\b)(\.\w+)?\b", "command touches a .env file"),
    (r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z)?sh\b", "piping a download into a shell"),
]


def main():
    try:
        command = json.load(sys.stdin)["tool_input"]["command"]
    except Exception:
        print("Blocked: guard could not read the hook input", file=sys.stderr)
        return 2
    for pattern, reason in RULES:
        if re.search(pattern, command, re.DOTALL):
            print(f"Blocked: {reason}. Tell the user; do not work around it.", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
