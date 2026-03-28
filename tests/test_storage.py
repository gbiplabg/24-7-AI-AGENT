"""
Tests for file_store — thread-safe JSON storage layer.
"""
from __future__ import annotations

import threading
from pathlib import Path

import pytest

from app.storage.file_store import (
    append_record,
    find_by_field,
    read_all,
    record_exists,
    write_report,
    read_report,
)


class TestAppendAndRead:
    def test_append_single_record(self, emails_file):
        rec = append_record(emails_file, {"subject": "Test", "sender": "a@b.com"})
        assert "id" in rec
        assert "created_at" in rec
        all_recs = read_all(emails_file)
        assert len(all_recs) == 1
        assert all_recs[0]["subject"] == "Test"

    def test_append_multiple_records(self, emails_file):
        for i in range(5):
            append_record(emails_file, {"index": i})
        assert len(read_all(emails_file)) == 5

    def test_append_preserves_existing(self, emails_file):
        append_record(emails_file, {"x": 1})
        append_record(emails_file, {"x": 2})
        data = read_all(emails_file)
        assert [r["x"] for r in data] == [1, 2]

    def test_read_empty_file(self, tmp_path):
        f = tmp_path / "empty.json"
        f.write_text("[]")
        assert read_all(f) == []

    def test_read_missing_file(self, tmp_path):
        f = tmp_path / "nonexistent.json"
        assert read_all(f) == []


class TestFilters:
    def test_find_by_field(self, emails_file):
        append_record(emails_file, {"category": "bill", "amount": 100})
        append_record(emails_file, {"category": "salary", "amount": 5000})
        append_record(emails_file, {"category": "bill", "amount": 200})

        bills = find_by_field(emails_file, "category", "bill")
        assert len(bills) == 2
        assert all(r["category"] == "bill" for r in bills)

    def test_record_exists_true(self, emails_file):
        append_record(emails_file, {"message_id": "unique-abc"})
        assert record_exists(emails_file, "message_id", "unique-abc") is True

    def test_record_exists_false(self, emails_file):
        assert record_exists(emails_file, "message_id", "does-not-exist") is False


class TestConcurrency:
    def test_concurrent_writes(self, emails_file):
        """Multiple threads writing simultaneously should not corrupt the file."""
        errors = []

        def writer(idx):
            try:
                append_record(emails_file, {"thread": idx, "value": idx * 10})
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Concurrent write errors: {errors}"
        records = read_all(emails_file)
        assert len(records) == 20


class TestReports:
    def test_write_and_read_report(self, tmp_path, monkeypatch):
        import app.config as cfg
        monkeypatch.setattr(cfg.settings, "reports_dir", tmp_path)

        write_report("test_report.md", "# Hello\nWorld")
        content = read_report("test_report.md")
        assert content == "# Hello\nWorld"

    def test_read_missing_report(self, tmp_path, monkeypatch):
        import app.config as cfg
        monkeypatch.setattr(cfg.settings, "reports_dir", tmp_path)
        assert read_report("ghost.md") is None
