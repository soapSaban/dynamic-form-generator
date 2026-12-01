"""Centralized rotating file and console logger for real-time monitoring."""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _resolve_log_path() -> Path:
    configured = os.getenv("LOG_FILE", "app.log").strip() or "app.log"
    path = Path(configured)
    return path if path.is_absolute() else BASE_DIR / path


def configure_logging() -> logging.Logger:
    """Configure application logger writing to app.log and stdout."""
    logger = logging.getLogger("dynamic_form_app")
    if logger.handlers:
        return logger

    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logger.setLevel(level)
    logger.propagate = False

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    log_path = _resolve_log_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=2_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


def get_log_file_path() -> Path:
    """Return the active rotating log file path."""
    return _resolve_log_path()


app_logger = configure_logging()
