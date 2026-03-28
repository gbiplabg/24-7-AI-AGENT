"""
Pytest configuration and shared fixtures.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# ── Override settings BEFORE importing app modules ────────────────────────────
os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("EMAIL_ADDRESS", "test@example.com")
os.environ.setdefault("EMAIL_PASSWORD", "testpass")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")  # separate test DB


@pytest.fixture(scope="session")
def tmp_data_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("data")


@pytest.fixture()
def emails_file(tmp_path):
    f = tmp_path / "emails.json"
    f.write_text("[]")
    return f


@pytest.fixture()
def finance_file(tmp_path):
    f = tmp_path / "finance.json"
    f.write_text("[]")
    return f


@pytest.fixture()
def sample_email():
    return {
        "uid": "9999",
        "message_id": "testmsg001",
        "subject": "Your Stripe payment of $99.00 was successful",
        "sender": "receipts@stripe.com",
        "timestamp": "2024-06-10T12:00:00+00:00",
        "body": "Hi, a payment of $99.00 USD was processed on your Stripe account for subscription renewal.",
    }


@pytest.fixture()
def sample_non_finance_email():
    return {
        "uid": "9998",
        "message_id": "testmsg002",
        "subject": "Weekend BBQ at Dave's",
        "sender": "dave@friend.com",
        "timestamp": "2024-06-10T09:00:00+00:00",
        "body": "Hey! Hosting a BBQ this Saturday. Bring drinks. See you at 3pm!",
    }


@pytest.fixture()
def api_client():
    from main import app
    return TestClient(app)
