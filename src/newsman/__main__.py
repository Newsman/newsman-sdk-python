"""Runs the command line tool: ``python -m newsman``. Run ``python -m newsman help``."""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
