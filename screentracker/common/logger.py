"""Logging setup (loguru)."""

import sys

from loguru import logger

from screentracker.paths import ensure_directories, log_path

_configured = False


def configure_logger(name: str = "application", verbose: bool = False):
    """Log to ``logs/<name>.log`` (rotated) and to stderr."""
    global _configured
    if _configured:
        return logger
    ensure_directories()
    logger.remove()
    logger.add(
        log_path() / f"{name}.log",
        level="DEBUG" if verbose else "INFO",
        rotation="5 MB",
        retention=5,
        enqueue=True,
        backtrace=True,
        diagnose=False,
    )
    if sys.stderr is not None:
        logger.add(sys.stderr, level="DEBUG" if verbose else "INFO")
    _configured = True
    return logger
