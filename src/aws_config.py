"""
Shared AWS config loader. Every script that talks to AWS reads its config
through here, straight from `.env` (never the ambient shell/OS environment
or a `~/.aws` profile) — see CLAUDE.md's "config via env vars, never
hardcoded" rule. Using `dotenv_values` instead of `load_dotenv` + `os.environ`
means an already-set ambient variable (e.g. a stale AWS_SESSION_TOKEN from
an unrelated AWS CLI/SSO session on the machine) can never silently shadow
what's actually in `.env`.
"""
from __future__ import annotations

import sys
from pathlib import Path

from dotenv import dotenv_values

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def load_env() -> dict[str, str | None]:
    return dotenv_values(ENV_PATH)


def update_env_file(updates: dict[str, str]) -> None:
    """Rewrites specific keys in .env in place -- preserves comments and
    any unrelated lines, updates a key in place if it already exists, else
    appends it. Used by the Settings page (backend/main.py's
    /api/settings). Since load_env() re-reads the file fresh on every
    call (see module docstring), a saved change takes effect on the very
    next request -- no backend restart needed."""
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    remaining = dict(updates)
    output_lines = []
    for line in lines:
        stripped = line.strip()
        if "=" in stripped and not stripped.startswith("#"):
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                output_lines.append(f"{key}={remaining.pop(key)}")
                continue
        output_lines.append(line)
    for key, value in remaining.items():
        output_lines.append(f"{key}={value}")
    ENV_PATH.write_text("\n".join(output_lines) + "\n", encoding="utf-8")


def require(config: dict[str, str | None], name: str) -> str:
    value = config.get(name)
    if not value:
        print(
            f"Missing required variable in {ENV_PATH}: {name} "
            f"(see .env.example)",
            file=sys.stderr,
        )
        sys.exit(1)
    return value


def client(service_name: str, config: dict[str, str | None]):
    import boto3

    return boto3.client(
        service_name,
        region_name=require(config, "AWS_REGION"),
        aws_access_key_id=require(config, "AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=require(config, "AWS_SECRET_ACCESS_KEY"),
        aws_session_token=config.get("AWS_SESSION_TOKEN") or None,
    )


def s3_client(config: dict[str, str | None]):
    return client("s3", config)
