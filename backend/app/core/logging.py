"""Logging configuration for ReconSmart.

Wraps ``loguru`` with sensible defaults:

* **Development** — human-readable, coloured, to stderr.
* **Production** — structured JSON, to stderr (suitable for log aggregators).

Call ``setup_logging()`` once at application startup (CLI or API entry point).
"""

from __future__ import annotations

import sys

from loguru import logger


def setup_logging(
    *,
    level: str = "INFO",
    json_output: bool = False,
) -> None:
    """Configure loguru for the application.

    Args:
        level: Minimum log level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        json_output: If True, emit structured JSON lines instead of
            human-readable text.  Use for production / log aggregation.
    """
    # Remove default loguru handler so we control the format entirely.
    logger.remove()

    if json_output:
        logger.add(
            sys.stderr,
            level=level,
            serialize=True,  # loguru's built-in JSON serialization
            enqueue=True,  # thread-safe
        )
    else:
        logger.add(
            sys.stderr,
            level=level,
            format=(
                "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
                "<level>{level: <8}</level> | "
                "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> — "
                "<level>{message}</level>"
            ),
            colorize=True,
            enqueue=True,
        )


__all__ = ["setup_logging", "logger"]
