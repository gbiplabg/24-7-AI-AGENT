"""
FastAPI endpoint integration tests.
Uses TestClient — no running server needed.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest


class TestHealthEndpoint:
    def test_health_returns_200(self, api_client):
        resp = api_client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert "timestamp" in body

    def test_health_has_version(self, api_client):
        resp = api_client.get("/health")
        assert resp.json()["version"] == "1.0.0"


class TestEmailsEndpoint:
    def test_get_emails_returns_list(self, api_client, tmp_path, monkeypatch):
        sample = [
            {"id": "1", "subject": "Hello", "sender": "a@b.com"},
            {"id": "2", "subject": "Invoice", "sender": "billing@co.com"},
        ]
        emails_file = tmp_path / "emails.json"
        emails_file.write_text(json.dumps(sample))

        import app.config as cfg
        monkeypatch.setattr(cfg.settings, "emails_file", emails_file)

        resp = api_client.get("/emails")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 2
        assert len(body["items"]) == 2

    def test_get_emails_pagination(self, api_client, tmp_path, monkeypatch):
        sample = [{"id": str(i)} for i in range(10)]
        emails_file = tmp_path / "emails.json"
        emails_file.write_text(json.dumps(sample))

        import app.config as cfg
        monkeypatch.setattr(cfg.settings, "emails_file", emails_file)

        resp = api_client.get("/emails?limit=3&skip=2")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 10
        assert len(body["items"]) == 3

    def test_get_emails_empty(self, api_client, tmp_path, monkeypatch):
        emails_file = tmp_path / "emails.json"
        emails_file.write_text("[]")

        import app.config as cfg
        monkeypatch.setattr(cfg.settings, "emails_file", emails_file)

        resp = api_client.get("/emails")
        assert resp.status_code == 200
        assert resp.json()["total"] == 0


class TestFinanceEndpoint:
    def _setup_finance_file(self, tmp_path, monkeypatch, records):
        finance_file = tmp_path / "finance.json"
        finance_file.write_text(json.dumps(records))
        import app.config as cfg
        monkeypatch.setattr(cfg.settings, "finance_file", finance_file)

    def test_get_all_finance(self, api_client, tmp_path, monkeypatch):
        self._setup_finance_file(tmp_path, monkeypatch, [
            {"id": "1", "category": "bill", "amount": 100},
            {"id": "2", "category": "salary", "amount": 5000},
        ])
        resp = api_client.get("/finance")
        assert resp.status_code == 200
        assert resp.json()["total"] == 2

    def test_filter_by_category(self, api_client, tmp_path, monkeypatch):
        self._setup_finance_file(tmp_path, monkeypatch, [
            {"id": "1", "category": "bill", "amount": 100},
            {"id": "2", "category": "salary", "amount": 5000},
            {"id": "3", "category": "bill", "amount": 200},
        ])
        resp = api_client.get("/finance?category=bill")
        assert resp.status_code == 200
        assert resp.json()["total"] == 2

    def test_filter_by_urgency(self, api_client, tmp_path, monkeypatch):
        self._setup_finance_file(tmp_path, monkeypatch, [
            {"id": "1", "urgency": "critical"},
            {"id": "2", "urgency": "low"},
        ])
        resp = api_client.get("/finance?urgency=critical")
        assert resp.json()["total"] == 1


class TestManualScanTrigger:
    def test_manual_scan_queued(self, api_client):
        mock_result = MagicMock()
        mock_result.id = "task-abc-123"
        with patch("app.api.routes.run_email_scan") as mock_task:
            mock_task.delay.return_value = mock_result
            resp = api_client.post("/trigger/manual-scan")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "queued"
        assert "task_id" in body

    def test_manual_scan_handles_celery_error(self, api_client):
        with patch("app.api.routes.run_email_scan") as mock_task:
            mock_task.delay.side_effect = Exception("Redis down")
            resp = api_client.post("/trigger/manual-scan")
        assert resp.status_code == 503


class TestReportsEndpoint:
    def test_list_reports(self, api_client, tmp_path, monkeypatch):
        (tmp_path / "daily_20240610.md").write_text("# Daily")
        (tmp_path / "weekly_20240610.md").write_text("# Weekly")

        import app.config as cfg
        monkeypatch.setattr(cfg.settings, "reports_dir", tmp_path)

        resp = api_client.get("/reports")
        assert resp.status_code == 200
        names = resp.json()["reports"]
        assert any("daily" in n for n in names)
