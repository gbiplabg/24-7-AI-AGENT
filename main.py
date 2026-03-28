"""
FinMail — AI Email Financial Intelligence System
FastAPI entry point.
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.config import settings
from app.utils.logger import app_logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    app_logger.info("FinMail API starting up (env=%s)", settings.app_env)
    settings.ensure_dirs()
    yield
    app_logger.info("FinMail API shutting down")


app = FastAPI(
    title="FinMail — Financial Email Intelligence",
    description="AI-powered email monitoring and financial data extraction system.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request timing middleware
@app.middleware("http")
async def add_process_time(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start
    response.headers["X-Process-Time"] = f"{duration:.4f}s"
    return response


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    app_logger.error("Unhandled exception on %s: %s", request.url, exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "path": str(request.url)},
    )


app.include_router(router)


# The problem with your current setup
# Your current code fetches only UNSEEN emails from IMAP. This means:

# ✅ New unread email → will be picked up
# ❌ If you open/read the email in Gmail before the 90s scan → it becomes SEEN → missed forever
# ❌ If 30+ unread emails pile up → only the latest 30 are processed (the limit=30 cap)


# I recommend these 3 fixes
# Fix 1 — Reduce poll interval to 30 seconds (catch emails faster)
# Fix 2 — Fetch by UID watermark (track the last seen UID, fetch everything newer — never miss an email even if you read it)
# Fix 3 — Mark as read after processing (clean up inbox automatically)
# Want me to implement all three? It's a targeted change to just email_service.py and tasks.py.