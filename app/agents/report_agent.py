"""
Report generation agent — uses the LLM to summarise stored finance data
into human-readable daily / weekly markdown reports.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.config import settings
from app.storage import file_store
from app.utils.logger import app_logger


_SYSTEM_PROMPT = """
You are a senior financial analyst writing internal reports.
You will receive a JSON array of financial email records.
Write a clear, concise markdown report that includes:

1. **Executive Summary** – key numbers and highlights
2. **Transactions Breakdown** – by category with totals
3. **Fraud / Risk Alerts** – flag any suspicious items
4. **Insights & Recommendations** – actionable bullet points

Use markdown formatting. Be precise and professional.
""".strip()


class ReportAgent:
    def __init__(self) -> None:
        self._llm = ChatOpenAI(
            model=settings.openai_model,
            temperature=0.3,
            api_key=settings.openai_api_key or None,
            max_tokens=2000,
        )

    def _get_records_since(self, days: int) -> list[dict]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        all_records = file_store.read_all(settings.finance_file)
        result = []
        for r in all_records:
            try:
                ts = datetime.fromisoformat(r.get("created_at", ""))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts >= cutoff:
                    result.append(r)
            except Exception:
                result.append(r)   # include if timestamp can't be parsed
        return result

    def _generate(self, records: list[dict], period_label: str) -> str:
        if not records:
            return f"# {period_label} Report\n\n_No finance-related emails found in this period._\n"

        payload = json.dumps(records, indent=2)[:8000]   # token guard
        user_msg = (
            f"Period: {period_label}\n"
            f"Records ({len(records)} items):\n\n{payload}"
        )

        messages = [
            SystemMessage(content=_SYSTEM_PROMPT),
            HumanMessage(content=user_msg),
        ]

        response = self._llm.invoke(messages)
        return response.content.strip()

    def daily_report(self) -> str:
        records = self._get_records_since(days=1)
        label = f"Daily – {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
        content = self._generate(records, label)

        filename = f"daily_{datetime.now(timezone.utc).strftime('%Y%m%d')}.md"
        file_store.write_report(filename, content)
        app_logger.info("Daily report generated → %s", filename)
        return content

    def weekly_report(self) -> str:
        records = self._get_records_since(days=7)
        label = f"Weekly – week ending {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
        content = self._generate(records, label)

        filename = f"weekly_{datetime.now(timezone.utc).strftime('%Y%m%d')}.md"
        file_store.write_report(filename, content)
        app_logger.info("Weekly report generated → %s", filename)
        return content


report_agent = ReportAgent()
