# """
# LangChain-based Finance Intelligence Agent.

# Responsibilities
# ────────────────
# 1. Classify whether an email is finance-related.
# 2. Extract structured financial data (amount, currency, category, …).
# 3. Return strict JSON — validated via Pydantic.
# """
# from __future__ import annotations

# import json
# from typing import Literal, Optional

# from langchain_core.messages import HumanMessage, SystemMessage
# from langchain_openai import ChatOpenAI
# from pydantic import BaseModel, Field
# from tenacity import retry, stop_after_attempt, wait_exponential

# from app.config import settings
# from app.utils.logger import app_logger


# # ── Output schema ─────────────────────────────────────────────────────────────

# class FinanceExtraction(BaseModel):
#     is_finance_related: bool
#     amount: Optional[float] = None
#     currency: Optional[str] = None
#     sender: Optional[str] = None
#     category: Optional[Literal[
#         "bill", "salary", "expense", "fraud_alert",
#         "investment", "transfer", "refund", "subscription",
#         "tax", "insurance", "loan", "other"
#     ]] = None
#     date: Optional[str] = None                 # ISO date string
#     urgency: Optional[Literal["low", "medium", "high", "critical"]] = None
#     summary: Optional[str] = None              # 1–2 sentence human summary
#     fraud_indicators: list[str] = Field(default_factory=list)


# # ── Prompts ───────────────────────────────────────────────────────────────────

# _SYSTEM_PROMPT = """
# You are a financial email intelligence agent.

# Your task:
# 1. Determine whether the email is finance-related (invoices, payments, salaries, bank alerts, fraud warnings, subscriptions, refunds, taxes, loans, investments, expenses, etc.).
# 2. If finance-related, extract the structured fields below.
# 3. Return ONLY a valid JSON object — no markdown fences, no extra text.

# JSON schema:
# {
#   "is_finance_related": true | false,
#   "amount": <float or null>,
#   "currency": "<ISO 4217 code or null>",
#   "sender": "<sender name / email>",
#   "category": "bill|salary|expense|fraud_alert|investment|transfer|refund|subscription|tax|insurance|loan|other|null",
#   "date": "<YYYY-MM-DD or null>",
#   "urgency": "low|medium|high|critical|null",
#   "summary": "<1–2 sentence plain-English summary or null>",
#   "fraud_indicators": ["<reason1>", ...]   // empty list if none
# }

# Rules:
# - amount should be a plain number without currency symbol.
# - If multiple amounts exist, pick the most significant one.
# - fraud_indicators: list suspicious patterns (e.g. urgent wire transfer request, mismatched sender domain, too-good offer).
# - If not finance-related, all fields except is_finance_related may be null / empty.
# """.strip()


# _USER_TEMPLATE = """
# Subject: {subject}
# From: {sender}
# Date: {timestamp}

# Body:
# {body}
# """.strip()


# # ── Agent ─────────────────────────────────────────────────────────────────────

# class FinanceAgent:
#     def __init__(self) -> None:
#         self._llm = ChatOpenAI(
#             model=settings.openai_model,
#             temperature=0,
#             api_key=settings.openai_api_key or None,
#         )

#     @retry(
#         stop=stop_after_attempt(3),
#         wait=wait_exponential(multiplier=1, min=2, max=10),
#         reraise=True,
#     )
#     def analyse(self, email: dict) -> FinanceExtraction:
#         """
#         Analyse a single email dict and return a FinanceExtraction.
#         Raises on unrecoverable LLM / parse errors (after retries).
#         """
#         user_msg = _USER_TEMPLATE.format(
#             subject=email.get("subject", ""),
#             sender=email.get("sender", ""),
#             timestamp=email.get("timestamp", ""),
#             body=email.get("body", "")[:3000],  # safety trim
#         )

#         messages = [
#             SystemMessage(content=_SYSTEM_PROMPT),
#             HumanMessage(content=user_msg),
#         ]

#         response = self._llm.invoke(messages)
#         raw = response.content.strip()

#         # Strip accidental markdown fences
#         if raw.startswith("```"):
#             raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0]

#         try:
#             data = json.loads(raw)
#             extraction = FinanceExtraction(**data)
#             app_logger.debug(
#                 "Email '%s' → finance=%s category=%s",
#                 email.get("subject", "?"),
#                 extraction.is_finance_related,
#                 extraction.category,
#             )
#             return extraction
#         except Exception as exc:
#             app_logger.error("Failed to parse LLM output: %s\nRaw: %s", exc, raw)
#             raise

#     def analyse_safe(self, email: dict) -> FinanceExtraction:
#         """Wrapper that never raises — returns a default on failure."""
#         try:
#             return self.analyse(email)
#         except Exception as exc:
#             app_logger.error("Finance agent failed for '%s': %s", email.get("subject"), exc)
#             return FinanceExtraction(is_finance_related=False)


# finance_agent = FinanceAgent()

"""
LangGraph StateGraph-based Finance Intelligence Agent.

Graph nodes
───────────
1. classify_node    → is this email finance-related?
2. extract_node     → extract amount, currency, category, date, urgency
3. fraud_node       → detect fraud / phishing signals
4. escalate_node    → bump urgency to critical if fraud confirmed
5. enrich_node      → add human-readable summary + insights
6. output_node      → assemble final FinanceExtraction

Conditional edges
─────────────────
classify  → END            (if not finance)
classify  → extract        (if finance)
fraud     → escalate_node  (if fraud detected)
fraud     → enrich_node    (if no fraud)
"""
from __future__ import annotations

import json
from typing import Literal, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field
from tenacity import retry, stop_after_attempt, wait_exponential
from typing_extensions import TypedDict

from app.config import settings
from app.utils.logger import app_logger


# ── Shared State ──────────────────────────────────────────────────────────────

class EmailState(TypedDict):
    """
    Shared state object passed between every node in the graph.
    Each node reads what it needs and writes its results back.
    """
    # Input
    email: dict

    # Node outputs (populated progressively)
    is_finance_related: bool
    amount: Optional[float]
    currency: Optional[str]
    sender: Optional[str]
    category: Optional[str]
    date: Optional[str]
    urgency: Optional[str]
    fraud_indicators: list[str]
    fraud_confirmed: bool
    summary: Optional[str]
    insights: list[str]
    error: Optional[str]


# ── Output Schema ─────────────────────────────────────────────────────────────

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
    date: Optional[str] = None
    urgency: Optional[Literal["low", "medium", "high", "critical"]] = None
    summary: Optional[str] = None
    fraud_indicators: list[str] = Field(default_factory=list)
    insights: list[str] = Field(default_factory=list)


# ── LLM Helper ────────────────────────────────────────────────────────────────

def _get_llm(temperature: float = 0.0) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.openai_model,
        temperature=temperature,
        api_key=settings.openai_api_key or None,
    )


def _call_llm(system: str, user: str) -> dict:
    """Call LLM and parse JSON response. Strips markdown fences if present."""
    llm = _get_llm()
    response = llm.invoke([
        SystemMessage(content=system),
        HumanMessage(content=user),
    ])
    raw = response.content.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return json.loads(raw)


# ── Node 1: Classify ─────────────────────────────────────────────────────────

_CLASSIFY_SYSTEM = """
You are an email classifier. Your ONLY job is to decide if an email is finance-related.

Finance-related means: invoices, payments, bank alerts, salaries, subscriptions,
refunds, taxes, loans, investments, expenses, wire transfers, fraud warnings.

Return ONLY this JSON, nothing else:
{
  "is_finance_related": true | false,
  "reason": "<one sentence why>"
}
""".strip()

def classify_node(state: EmailState) -> EmailState:
    """Node 1 - Decide if the email is finance-related."""
    app_logger.debug("[Graph] classify_node -> '%s'", state["email"].get("subject"))
    try:
        email = state["email"]
        user_msg = f"Subject: {email.get('subject','')}\nFrom: {email.get('sender','')}\nBody: {email.get('body','')[:1500]}"
        result = _call_llm(_CLASSIFY_SYSTEM, user_msg)
        state["is_finance_related"] = result.get("is_finance_related", False)
        app_logger.info("[Graph] classify_node -> is_finance=%s | %s",
            state["is_finance_related"], result.get("reason", ""))
    except Exception as exc:
        app_logger.error("[Graph] classify_node failed: %s", exc)
        state["is_finance_related"] = False
        state["error"] = str(exc)
    return state


# ── Node 2: Extract ───────────────────────────────────────────────────────────

_EXTRACT_SYSTEM = """
You are a financial data extractor. Extract structured data from the email.

Return ONLY this JSON, nothing else:
{
  "amount": <float or null>,
  "currency": "<ISO 4217 code or null>",
  "sender": "<sender name or email>",
  "category": "bill|salary|expense|fraud_alert|investment|transfer|refund|subscription|tax|insurance|loan|other",
  "date": "<YYYY-MM-DD or null>"
}

Rules:
- amount: plain number without currency symbol. If multiple, pick the most significant.
- currency: 3-letter code e.g. USD, EUR, INR, GBP
- category: pick the single best match
""".strip()

def extract_node(state: EmailState) -> EmailState:
    """Node 2 - Extract structured financial fields."""
    app_logger.debug("[Graph] extract_node running")
    try:
        email = state["email"]
        user_msg = f"Subject: {email.get('subject','')}\nFrom: {email.get('sender','')}\nBody: {email.get('body','')[:2000]}"
        result = _call_llm(_EXTRACT_SYSTEM, user_msg)
        state["amount"]   = result.get("amount")
        state["currency"] = result.get("currency")
        state["sender"]   = result.get("sender") or email.get("sender")
        state["category"] = result.get("category")
        state["date"]     = result.get("date")
        app_logger.info("[Graph] extract_node -> amount=%s %s category=%s",
            state["currency"], state["amount"], state["category"])
    except Exception as exc:
        app_logger.error("[Graph] extract_node failed: %s", exc)
        state["error"] = str(exc)
    return state


# ── Node 3: Fraud Check ───────────────────────────────────────────────────────

_FRAUD_SYSTEM = """
You are a fraud detection specialist. Analyse this email for phishing, scams, or fraud.

Look for:
- Mismatched or lookalike sender domains (e.g. paypa1.com, bankk-of-america.com)
- Urgent requests for wire transfers or gift cards
- Threats ("your account will be closed", "act NOW")
- Requests to click suspicious links
- Too-good-to-be-true offers
- Impersonation of known brands

Return ONLY this JSON, nothing else:
{
  "fraud_confirmed": true | false,
  "fraud_indicators": ["<indicator1>", "<indicator2>", ...]
}

If no fraud signals, return: {"fraud_confirmed": false, "fraud_indicators": []}
""".strip()

def fraud_node(state: EmailState) -> EmailState:
    """Node 3 - Detect fraud and phishing signals."""
    app_logger.debug("[Graph] fraud_node running")
    try:
        email = state["email"]
        user_msg = (
            f"Subject: {email.get('subject','')}\n"
            f"From: {email.get('sender','')}\n"
            f"Body: {email.get('body','')[:2000]}"
        )
        result = _call_llm(_FRAUD_SYSTEM, user_msg)
        state["fraud_confirmed"]  = result.get("fraud_confirmed", False)
        state["fraud_indicators"] = result.get("fraud_indicators", [])
        if state["fraud_confirmed"]:
            app_logger.warning("[Graph] fraud_node -> FRAUD DETECTED: %s", state["fraud_indicators"])
        else:
            app_logger.info("[Graph] fraud_node -> No fraud detected")
    except Exception as exc:
        app_logger.error("[Graph] fraud_node failed: %s", exc)
        state["fraud_confirmed"]  = False
        state["fraud_indicators"] = []
    return state


# ── Node 4: Escalate (fraud path) ────────────────────────────────────────────

def escalate_node(state: EmailState) -> EmailState:
    """
    Node 4a - Fraud confirmed path.
    Overrides category to fraud_alert and urgency to critical.
    No LLM call needed - pure logic.
    """
    app_logger.warning("[Graph] escalate_node -> setting urgency=critical, category=fraud_alert")
    state["category"] = "fraud_alert"
    state["urgency"]  = "critical"
    return state


# ── Node 5: Enrich (normal path) ─────────────────────────────────────────────

_ENRICH_SYSTEM = """
You are a financial analyst assistant. Given the extracted email data, do two things:

1. Write a 1-2 sentence plain-English summary for a busy executive.
2. Provide 1-3 short actionable insights or observations.

Return ONLY this JSON, nothing else:
{
  "urgency": "low|medium|high|critical",
  "summary": "<1-2 sentence summary>",
  "insights": ["<insight1>", "<insight2>"]
}

Urgency guide:
- critical: fraud, immediate action required
- high: large unexpected amount, payment overdue
- medium: regular bills, subscriptions, moderate amounts
- low: routine notifications, small amounts
""".strip()

def enrich_node(state: EmailState) -> EmailState:
    """Node 5a - Normal path. Adds urgency, summary, and insights."""
    app_logger.debug("[Graph] enrich_node running")
    try:
        email = state["email"]
        context = (
            f"Subject: {email.get('subject','')}\n"
            f"Category: {state.get('category','unknown')}\n"
            f"Amount: {state.get('currency','')} {state.get('amount','unknown')}\n"
            f"Date: {state.get('date','unknown')}\n"
            f"Body excerpt: {email.get('body','')[:800]}"
        )
        result = _call_llm(_ENRICH_SYSTEM, context)
        state["urgency"]  = result.get("urgency", "low")
        state["summary"]  = result.get("summary")
        state["insights"] = result.get("insights", [])
        app_logger.info("[Graph] enrich_node -> urgency=%s summary='%s'",
            state["urgency"], state.get("summary","")[:60])
    except Exception as exc:
        app_logger.error("[Graph] enrich_node failed: %s", exc)
        state["urgency"]  = "medium"
        state["insights"] = []
    return state


# ── Node 6: Output ────────────────────────────────────────────────────────────

def output_node(state: EmailState) -> EmailState:
    """Node 6 - Final assembly. No LLM call - pure merge logic."""
    app_logger.debug("[Graph] output_node -> assembling final result")

    if state.get("fraud_confirmed") and not state.get("urgency"):
        state["urgency"] = "critical"

    if state.get("fraud_confirmed") and not state.get("summary"):
        indicators = ", ".join(state.get("fraud_indicators", []))
        state["summary"] = f"Suspected fraud/phishing email. Indicators: {indicators}"

    app_logger.info(
        "[Graph] output_node -> FINAL: finance=%s category=%s urgency=%s fraud=%s",
        state["is_finance_related"], state.get("category"),
        state.get("urgency"), state.get("fraud_confirmed"),
    )
    return state


# ── Conditional Edge Functions ────────────────────────────────────────────────

def route_after_classify(state: EmailState) -> str:
    """After classify: go to extract if finance, else END."""
    if state.get("is_finance_related"):
        return "extract"
    return END


def route_after_fraud(state: EmailState) -> str:
    """After fraud check: escalate if fraud confirmed, else enrich."""
    if state.get("fraud_confirmed"):
        return "escalate"
    return "enrich"


# ── Build the Graph ───────────────────────────────────────────────────────────

def _build_graph():
    graph = StateGraph(EmailState)

    # Register nodes
    graph.add_node("classify",  classify_node)
    graph.add_node("extract",   extract_node)
    graph.add_node("fraud",     fraud_node)
    graph.add_node("escalate",  escalate_node)
    graph.add_node("enrich",    enrich_node)
    graph.add_node("output",    output_node)

    # Entry point
    graph.set_entry_point("classify")

    # Edges
    graph.add_conditional_edges(
        "classify",
        route_after_classify,
        {"extract": "extract", END: END}
    )
    graph.add_edge("extract", "fraud")
    graph.add_conditional_edges(
        "fraud",
        route_after_fraud,
        {"escalate": "escalate", "enrich": "enrich"}
    )
    graph.add_edge("escalate", "output")
    graph.add_edge("enrich",   "output")
    graph.add_edge("output",   END)

    return graph.compile()


# ── Public Agent Class ────────────────────────────────────────────────────────

class FinanceAgent:
    def __init__(self):
        self._graph = _build_graph()
        app_logger.info("FinanceAgent LangGraph StateGraph compiled successfully")

    def _initial_state(self, email: dict) -> EmailState:
        return EmailState(
            email=email,
            is_finance_related=False,
            amount=None,
            currency=None,
            sender=email.get("sender"),
            category=None,
            date=None,
            urgency=None,
            fraud_indicators=[],
            fraud_confirmed=False,
            summary=None,
            insights=[],
            error=None,
        )

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=2, max=8), reraise=True)
    def analyse(self, email: dict) -> FinanceExtraction:
        """Run the full LangGraph pipeline on one email."""
        initial     = self._initial_state(email)
        final_state = self._graph.invoke(initial)

        return FinanceExtraction(
            is_finance_related = final_state.get("is_finance_related", False),
            amount             = final_state.get("amount"),
            currency           = final_state.get("currency"),
            sender             = final_state.get("sender"),
            category           = final_state.get("category"),
            date               = final_state.get("date"),
            urgency            = final_state.get("urgency"),
            summary            = final_state.get("summary"),
            fraud_indicators   = final_state.get("fraud_indicators", []),
            insights           = final_state.get("insights", []),
        )

    def analyse_safe(self, email: dict) -> FinanceExtraction:
        """Never raises - returns a safe default on any failure."""
        try:
            return self.analyse(email)
        except Exception as exc:
            app_logger.error("FinanceAgent graph failed for '%s': %s", email.get("subject"), exc)
            return FinanceExtraction(is_finance_related=False)


finance_agent = FinanceAgent()
from IPython.display import Image, display

png_bytes = finance_agent._graph.get_graph().draw_mermaid_png(
    output_file_path="finance_graph.png"
)

display(Image(png_bytes))