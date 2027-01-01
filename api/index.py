"""Vercel Python Serverless entrypoint serving Crossword AI Studio.

Reuses the exact same `DashboardHandler` (BaseHTTPRequestHandler) as local
`python dashboard/server.py`, with zero duplicated routing or UI code.
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.server import DashboardHandler  # noqa: E402


class handler(DashboardHandler):  # noqa: N801 - Vercel requires lowercase `handler`
    """Vercel Serverless Function entrypoint."""
