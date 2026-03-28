"""
LangChain-based Finance Intelligence Agent.

Responsibilities
────────────────
1. Classify whether an email is finance-related.
2. Extract structured financial data (amount, currency, category, …).
3. Return strict JSON — validated via Pydantic.
"""
from __future__ import annotations

import json
from typing import Literal, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.utils.logger import app_logger


# ── Output schema ─────────────────────────────────────────────────────────────

class FinanceExtraction(BaseModel):
    is_finance_related: bool
    amount: Optional[float] = None
    currency: Optional[str] = None
    sender: Optional[str] = None
    category: Optional[Literal[
        "bill", "salary", "expense", "fraud_alert",
        "investment", "transfer", "refund", "subscription",
        "tax", "insurance", "loan", "other"
    ]] = None
    date: Optional[str] = None                 # ISO date string
    urgency: Optional[Literal["low", "medium", "high", "critical"]] = None
    summary: Optional[str] = None              # 1–2 sentence human summary
    fraud_indicators: list[str] = Field(default_factory=list)


# ── Prompts ───────────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """
You are a financial email intelligence agent.

Your task:
1. Determine whether the email is finance-related (invoices, payments, salaries, bank alerts, fraud warnings, subscriptions, refunds, taxes, loans, investments, expenses, etc.).
2. If finance-related, extract the structured fields below.
3. Return ONLY a valid JSON object — no markdown fences, no extra text.

JSON schema:
{
  "is_finance_related": true | false,
  "amount": <float or null>,
  "currency": "<ISO 4217 code or null>",
  "sender": "<sender name / email>",
  "category": "bill|salary|expense|fraud_alert|investment|transfer|refund|subscription|tax|insurance|loan|other|null",
  "date": "<YYYY-MM-DD or null>",
  "urgency": "low|medium|high|critical|null",
  "summary": "<1–2 sentence plain-English summary or null>",
  "fraud_indicators": ["<reason1>", ...]   // empty list if none
}

Rules:
- amount should be a plain number without currency symbol.
- If multiple amounts exist, pick the most significant one.
- fraud_indicators: list suspicious patterns (e.g. urgent wire transfer request, mismatched sender domain, too-good offer).
- If not finance-related, all fields except is_finance_related may be null / empty.
""".strip()


_USER_TEMPLATE = """
Subject: {subject}
From: {sender}
Date: {timestamp}

Body:
{body}
""".strip()


# ── Agent ─────────────────────────────────────────────────────────────────────

class FinanceAgent:
    def __init__(self) -> None:
        self._llm = ChatOpenAI(
            model=settings.openai_model,
            temperature=0,
            api_key=settings.openai_api_key or None,
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    def analyse(self, email: dict) -> FinanceExtraction:
        """
        Analyse a single email dict and return a FinanceExtraction.
        Raises on unrecoverable LLM / parse errors (after retries).
        """
        user_msg = _USER_TEMPLATE.format(
            subject=email.get("subject", ""),
            sender=email.get("sender", ""),
            timestamp=email.get("timestamp", ""),
            body=email.get("body", "")[:3000],  # safety trim
        )

        messages = [
            SystemMessage(content=_SYSTEM_PROMPT),
            HumanMessage(content=user_msg),
        ]

        response = self._llm.invoke(messages)
        raw = response.content.strip()

        # Strip accidental markdown fences
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0]

        try:
            data = json.loads(raw)
            extraction = FinanceExtraction(**data)
            app_logger.debug(
                "Email '%s' → finance=%s category=%s",
                email.get("subject", "?"),
                extraction.is_finance_related,
                extraction.category,
            )
            return extraction
        except Exception as exc:
            app_logger.error("Failed to parse LLM output: %s\nRaw: %s", exc, raw)
            raise

    def analyse_safe(self, email: dict) -> FinanceExtraction:
        """Wrapper that never raises — returns a default on failure."""
        try:
            return self.analyse(email)
        except Exception as exc:
            app_logger.error("Finance agent failed for '%s': %s", email.get("subject"), exc)
            return FinanceExtraction(is_finance_related=False)


finance_agent = FinanceAgent()
