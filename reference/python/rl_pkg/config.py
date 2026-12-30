"""Stub of gateway/config.py: only utc_ts, so the upstream relative import works unchanged."""
import time


def utc_ts() -> int:
    """Wall-clock seconds (the harness always injects its own clock, so this is never used)."""
    return int(time.time())
