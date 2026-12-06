"""Shared pytest fixtures for the Avirta test suite."""
import os
import sys

import pytest

# Ensure the project root is importable when tests run from any CWD.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


# Account data written by tests goes to a throwaway folder, never the project,
# and no real sign-in settings are ever read (set before the app is imported).
import tempfile  # noqa: E402

os.environ["ACCOUNTS_DIR"] = tempfile.mkdtemp(prefix="avirta-test-accounts-")
os.environ.pop("ACCOUNT_STORE", None)
for _name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "ADMIN_GOOGLE_EMAIL"):
    os.environ[_name] = ""

# Tests read secrets from environment variables only: without a project id the
# loader never asks Secret Manager, so real secrets cannot leak into a test run
# (for example in Cloud Build, where the build account can read them).
from contents.admin_controls import secret_loader as _secret_loader  # noqa: E402

_secret_loader._PROJECT_ID_CACHE.update(value=None, resolved=True)


@pytest.fixture(autouse=True)
def fresh_accounts(tmp_path, monkeypatch):
    """Every test starts with an empty account store and no cached counts."""
    from contents.accounts import google_auth, host_settings, migration, site_settings, store, usage

    monkeypatch.setattr(_secret_loader, "_detect_project_id", lambda: None)
    store.set_backend(store.JsonAccountBackend(str(tmp_path / "accounts")))
    for module in (usage, google_auth, migration, site_settings, host_settings):
        module.reset_cache()
    yield
    for module in (usage, google_auth, migration, site_settings, host_settings):
        module.reset_cache()


@pytest.fixture(scope="session")
def app():
    """Import the Flask app once per test session in testing mode."""
    from app import app as flask_app

    flask_app.config.update(TESTING=True)
    return flask_app


@pytest.fixture()
def client(app):
    """A Flask test client for issuing requests without a real server."""
    return app.test_client()
