"""
Shared config loader. Every script that talks to AWS (or needs any other
project config) reads it through here.

Primary source is a literal `.env` file (never the ambient shell/OS
environment) — see CLAUDE.md's "config via env vars, never hardcoded" rule.
Using `dotenv_values` instead of `load_dotenv` + `os.environ` means an
already-set ambient variable (e.g. a stale AWS_SESSION_TOKEN from an
unrelated AWS CLI/SSO session on the local machine) can never silently
shadow what's actually in `.env`.

Hosted platforms (Railway, Render, Vercel, ...) don't deploy a `.env` file
at all -- `.env` is gitignored on purpose, since it holds real secrets. On
those platforms config is set as real process environment variables via
the platform's own dashboard, which is the deliberate, authoritative
config mechanism there (not "accidental ambient leakage" the way a local
shell variable would be). So: `.env` file wins when present (protects the
local-dev guarantee above, unchanged); any key missing from the file falls
back to the real environment. Locally, where `.env` has every key, that
fallback path never triggers, so local behavior doesn't change.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import dotenv_values

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

# Every key any part of the app reads through load_env() -- kept in one
# list so the environment-variable fallback (for hosted platforms with no
# .env file) covers all of them, not just AWS credentials.
CONFIG_KEYS = [
    "SOURCE_DOCUMENTS_URL",
    "TEST_MODE",
    "ALLOWED_ORIGINS",
    "AWS_REGION",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "S3_RAW_BUCKET_NAME",
    "S3_VECTORS_BUCKET_NAME",
    "S3_VECTORS_INDEX_NAME",
]


def load_env() -> dict[str, str | None]:
    config = dict(dotenv_values(ENV_PATH))
    for key in CONFIG_KEYS:
        if not config.get(key):
            env_value = os.environ.get(key)
            if env_value:
                config[key] = env_value
    return config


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
