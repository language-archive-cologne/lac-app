# These tests start the repository's own probe module with a fixed interpreter.
# ruff: noqa: S603

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
DEV_SETTINGS = REPO_ROOT / "config" / "settings" / "dev.py"
PROBE = "tests.dev_settings_probe"
WHITENOISE = "whitenoise.middleware.WhiteNoiseMiddleware"

# The private variables production.py requires, with harmless values.
SETTINGS_ENV = {
    "DJANGO_SETTINGS_MODULE": "config.settings.dev",
    "DATABASE_URL": "postgres://user:pass@localhost:5432/lacos_dev",
    "DJANGO_SECRET_KEY": "test-secret",
    "DJANGO_ADMIN_URL": "admin/",
    "DJANGO_DEFAULT_FROM_EMAIL": "lacos <noreply@example.org>",
    "DJANGO_EMAIL_HOST": "localhost",
    "DJANGO_EMAIL_PORT": "25",
    "DJANGO_EMAIL_USE_TLS": "false",
    "AWS_ACCESS_KEY_ID": "test",
    "AWS_SECRET_ACCESS_KEY": "test",
    "AWS_S3_REGION_NAME": "us-east-1",
    "AWS_S3_ENDPOINT_URL": "https://s3.example.org",
    "AWS_STORAGE_BUCKET_NAME": "lacos-dev",
    "AWS_PRODUCTION_BUCKET_NAME": "lacos-dev",
    "SAML_LOGIN_ENABLED": "false",
    "SEARCH_ALTCHA_ENABLED": "false",
    **{
        name: "1"
        for name in (
            "SEARCH_ALTCHA_ACCESS_TTL_SECONDS",
            "SEARCH_ALTCHA_VERIFY_RATE_LIMIT",
            "SEARCH_ALTCHA_VERIFY_RATE_WINDOW_SECONDS",
            "SEARCH_GRANT_RATE_LIMIT",
            "SEARCH_GRANT_RATE_WINDOW_SECONDS",
            "SEARCH_MAX_CONCURRENT_REQUESTS",
            "SEARCH_CAPACITY_SLOT_TIMEOUT_SECONDS",
            "SEARCH_CAPACITY_RETRY_SECONDS",
        )
    },
}


def load_dev_settings(**overrides: str) -> dict:
    """Load the dev settings in a new interpreter and return what they resolve to."""
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("S3_", "AWS_", "DJANGO_", "SAML_", "SEARCH_"))
    }
    env.update(SETTINGS_ENV, **overrides)
    completed = subprocess.run(
        [sys.executable, "-m", PROBE],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout.strip().splitlines()[-1])


def test_dev_settings_keep_the_debug_pages_off():
    state = load_dev_settings()

    assert state["debug"] is False
    assert state["segment_links_local"] is True


def test_dev_settings_turn_debug_on_only_when_asked():
    assert load_dev_settings(DJANGO_DEBUG="true")["debug"] is True


@pytest.mark.parametrize("local_static", ["false", "true"])
def test_dev_settings_serve_static_files_without_debug(local_static):
    state = load_dev_settings(DJANGO_USE_LOCAL_STATIC=local_static)

    assert state["middleware"] == [
        "django.middleware.security.SecurityMiddleware",
        WHITENOISE,
    ]
    assert state["whitenoise_count"] == 1


def test_dev_local_static_disables_collectfasta():
    """dev.py inherits collectfasta (boto3 strategy) from production but can
    override STORAGES to local StaticFilesStorage; collectstatic then crashes
    with "'StaticFilesStorage' object has no attribute 'entries'" unless
    collectfasta is disabled alongside the storage override."""
    source = DEV_SETTINGS.read_text()

    local_static_override = source.index(
        "django.contrib.staticfiles.storage.StaticFilesStorage",
    )
    assert "COLLECTFASTA_ENABLED = False" in source[local_static_override:]
