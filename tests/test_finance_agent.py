"""
Tests for the FinanceAgent — LLM is mocked so no API key needed.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from app.agents.finance_agent import FinanceAgent, FinanceExtraction


def _mock_llm_response(payload: dict):
    """Return a mock ChatOpenAI response with the given JSON payload."""
    mock_resp = MagicMock()
    mock_resp.content = json.dumps(payload)
    return mock_resp


class TestFinanceAgentClassification:
    def _agent_with_mock(self, response_payload: dict) -> FinanceAgent:
        agent = FinanceAgent.__new__(FinanceAgent)
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = _mock_llm_response(response_payload)
        agent._llm = mock_llm
        return agent

    def test_finance_email_detected(self, sample_email):
        payload = {
            "is_finance_related": True,
            "amount": 99.0,
            "currency": "USD",
            "sender": "receipts@stripe.com",
            "category": "subscription",
            "date": "2024-06-10",
            "urgency": "low",
            "summary": "Stripe subscription renewal for $99.",
            "fraud_indicators": [],
        }
        agent = self._agent_with_mock(payload)
        result = agent.analyse(sample_email)

        assert result.is_finance_related is True
        assert result.amount == 99.0
        assert result.currency == "USD"
        assert result.category == "subscription"
        assert result.urgency == "low"

    def test_non_finance_email(self, sample_non_finance_email):
        payload = {
            "is_finance_related": False,
            "amount": None,
            "currency": None,
            "sender": None,
            "category": None,
            "date": None,
            "urgency": None,
            "summary": None,
            "fraud_indicators": [],
        }
        agent = self._agent_with_mock(payload)
        result = agent.analyse(sample_non_finance_email)
        assert result.is_finance_related is False
        assert result.amount is None

    def test_fraud_alert_detected(self):
        fraud_email = {
            "subject": "URGENT: Wire $5000 NOW or lose account",
            "sender": "security@b4nk-alert.com",
            "timestamp": "2024-06-10T00:00:00+00:00",
            "body": "Your account is at risk. Wire $5000 immediately to secure it.",
        }
        payload = {
            "is_finance_related": True,
            "amount": 5000.0,
            "currency": "USD",
            "sender": "security@b4nk-alert.com",
            "category": "fraud_alert",
            "date": "2024-06-10",
            "urgency": "critical",
            "summary": "Suspected phishing email demanding urgent wire transfer.",
            "fraud_indicators": [
                "Misspelled domain",
                "Urgent wire transfer request",
                "Threatening language",
            ],
        }
        agent = self._agent_with_mock(payload)
        result = agent.analyse(fraud_email)
        assert result.category == "fraud_alert"
        assert result.urgency == "critical"
        assert len(result.fraud_indicators) == 3

    def test_markdown_fences_stripped(self, sample_email):
        """LLM occasionally wraps output in ```json fences — should be handled."""
        inner = json.dumps({
            "is_finance_related": True,
            "amount": 50.0,
            "currency": "EUR",
            "sender": "test@bank.de",
            "category": "bill",
            "date": "2024-06-01",
            "urgency": "medium",
            "summary": "Bill payment.",
            "fraud_indicators": [],
        })
        fenced = f"```json\n{inner}\n```"

        agent = FinanceAgent.__new__(FinanceAgent)
        mock_llm = MagicMock()
        mock_resp = MagicMock()
        mock_resp.content = fenced
        mock_llm.invoke.return_value = mock_resp
        agent._llm = mock_llm

        result = agent.analyse(sample_email)
        assert result.is_finance_related is True
        assert result.currency == "EUR"

    def test_analyse_safe_returns_default_on_error(self, sample_email):
        """analyse_safe must never raise."""
        agent = FinanceAgent.__new__(FinanceAgent)
        mock_llm = MagicMock()
        mock_llm.invoke.side_effect = RuntimeError("LLM unavailable")
        agent._llm = mock_llm

        result = agent.analyse_safe(sample_email)
        assert isinstance(result, FinanceExtraction)
        assert result.is_finance_related is False


class TestFinanceExtractionSchema:
    def test_valid_full_payload(self):
        data = {
            "is_finance_related": True,
            "amount": 1234.56,
            "currency": "GBP",
            "sender": "billing@service.co.uk",
            "category": "salary",
            "date": "2024-05-31",
            "urgency": "low",
            "summary": "Monthly salary deposit.",
            "fraud_indicators": [],
        }
        ext = FinanceExtraction(**data)
        assert ext.amount == 1234.56
        assert ext.category == "salary"

    def test_minimal_payload(self):
        ext = FinanceExtraction(is_finance_related=False)
        assert ext.amount is None
        assert ext.fraud_indicators == []

    def test_invalid_category_raises(self):
        with pytest.raises(Exception):
            FinanceExtraction(is_finance_related=True, category="nonsense")
