"""
FileCheckAgent
──────────────
Reads an email, extracts any file names mentioned in the body using an LLM,
then checks each name against a local registry (expected_files.txt).

Returns a FileCheckResult with:
  - found    : list[str]  — files present in registry
  - missing  : list[str]  — files NOT in registry
  - all_mentioned : list[str] — every file name the LLM spotted
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional
from langchain_ollama import ChatOllama

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.config import settings

app_logger = logging.getLogger(__name__)


# ── Config ────────────────────────────────────────────────────────────────────

# Path to the text file that holds one expected filename per line
REGISTRY_PATH = Path(settings.file_registry_path)   # e.g. "data/expected_files.txt"


# ── Output Schema ─────────────────────────────────────────────────────────────

class FileCheckResult(BaseModel):
    all_mentioned: list[str] = Field(default_factory=list)
    found:         list[str] = Field(default_factory=list)
    missing:       list[str] = Field(default_factory=list)
    error:         Optional[str] = None


# ── Registry helpers ──────────────────────────────────────────────────────────

def _load_registry() -> set[str]:
    """
    Read expected_files.txt and return a set of normalised file names.
    One file name per line; blank lines and # comments are ignored.
    Names are lowercased and stripped for fuzzy-safe comparison.
    """
    if not REGISTRY_PATH.exists():
        app_logger.warning("Registry file not found: %s", REGISTRY_PATH)
        return set()

    names: set[str] = set()
    for raw in REGISTRY_PATH.read_text(encoding="utf-8").splitlines():
        name = raw.strip()
        if name and not name.startswith("#"):
            names.add(name.lower())
    app_logger.debug("Registry loaded: %d entries from %s", len(names), REGISTRY_PATH)
    return names


# ── LLM prompt ────────────────────────────────────────────────────────────────

_EXTRACT_SYSTEM = """
You are a precise file-name extraction assistant.

Your ONLY job: identify every file name mentioned in the email body.

A file name:
- Has an extension  (e.g. report.pdf, invoice_jan.xlsx, data-2024.csv, summary.docx)
- May contain letters, numbers, underscores, hyphens, or dots before the extension
- Is NOT a URL, domain, or email address

Return ONLY this JSON — nothing else, no markdown:
{
  "file_names": ["name1.ext", "name2.ext"]
}

If no file names are found return: {"file_names": []}
""".strip()

# llm = ChatOllama(
#     model="gpt-oss:20b",
#     validate_model_on_init=True,
#     temperature=0,
# )

def _extract_file_names_via_llm(email: dict) -> list[str]:
    """Call the LLM to extract file names from the email body."""
    llm = ChatOpenAI(
        model=settings.openai_model,
        temperature=0.0,
        api_key=settings.openai_api_key or None,
    )
    # llm = ChatOllama(
    #     model="qwen3.5:0.8b",
    #     validate_model_on_init=True,
    #     temperature=0,
    # )

    subject = email.get("subject", "")
    body    = email.get("body", "")[:3000]   # token guard

    user_msg = f"Subject: {subject}\n\nBody:\n{body}"

    response = llm.invoke([
        SystemMessage(content=_EXTRACT_SYSTEM),
        HumanMessage(content=user_msg),
    ])

    raw = response.content.strip()
    # Strip markdown fences if present
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    parsed = json.loads(raw)
    names  = parsed.get("file_names", [])
    app_logger.info("[FileCheckAgent] LLM extracted %d file name(s): %s", len(names), names)
    return [n.strip() for n in names if isinstance(n, str) and n.strip()]


# ── Main Agent ────────────────────────────────────────────────────────────────

# class FileCheckAgent:
#     """
#     Stateless agent — call .check(email_dict) for each email.
#     No LangGraph needed: the logic is a simple linear pipeline.
#     """

#     def check(self, email: dict) -> FileCheckResult:
#         try:
#             # Step 1 — extract file names from email body via LLM
#             mentioned = _extract_file_names_via_llm(email)

#             if not mentioned:
#                 app_logger.info(
#                     "[FileCheckAgent] No file names found in '%s'",
#                     email.get("subject")
#                 )
#                 return FileCheckResult(all_mentioned=[], found=[], missing=[])

#             # Step 2 — load registry and match
#             # registry = _load_registry()
       
#             registry = {f.lower() for f in _load_registry()}
#             found:   list[str] = []
#             missing: list[str] = []

#             for name in mentioned:
                
#                 if name.lower() in registry:
#                     found.append(name)
#                 else:
#                     missing.append(name)

#             app_logger.info(
#                 "[FileCheckAgent] subject='%s' | mentioned=%s | found=%s | missing=%s",
#                 email.get("subject"), mentioned, found, missing,
#             )
#             return FileCheckResult(
#                 all_mentioned=mentioned,
#                 found=found,
#                 missing=missing,
#             )

#         except Exception as exc:
#             app_logger.error("[FileCheckAgent] check() failed: %s", exc)
#             return FileCheckResult(error=str(exc))

#     def check_safe(self, email: dict) -> FileCheckResult:
#         """Never raises."""
#         try:
#             return self.check(email)
#         except Exception as exc:
#             app_logger.error("[FileCheckAgent] check_safe() swallowed: %s", exc)
#             return FileCheckResult(error=str(exc))


# # Singleton
# file_check_agent = FileCheckAgent()



class FileCheckAgent:
    """
    Stateless agent — call .check(email_dict) for each email.
    """
 
    def check(self, email_data: dict) -> "FileCheckResult":
        try:
            mentioned = _extract_file_names_via_llm(email_data)
 
            if not mentioned:
                app_logger.info(
                    "[FileCheckAgent] No file names found in '%s'",
                    email_data.get("subject"),
                )
                return FileCheckResult(all_mentioned=[], found=[], missing=[])
 
            registry = {f.lower() for f in _load_registry()}
            found:   list[str] = []
            missing: list[str] = []
 
            for name in mentioned:
                (found if name.lower() in registry else missing).append(name)
 
            app_logger.info(
                "[FileCheckAgent] subject='%s' | mentioned=%s | found=%s | missing=%s",
                email_data.get("subject"), mentioned, found, missing,
            )
            return FileCheckResult(all_mentioned=mentioned, found=found, missing=missing)
 
        except Exception as exc:
            app_logger.error("[FileCheckAgent] check() failed: %s", exc)
            return FileCheckResult(error=str(exc))
 
    def check_safe(self, email_data: dict) -> "FileCheckResult":
        """Never raises."""
        try:
            return self.check(email_data)
        except Exception as exc:
            app_logger.error("[FileCheckAgent] check_safe() swallowed: %s", exc)
            return FileCheckResult(error=str(exc))
 
 
file_check_agent = FileCheckAgent()