"""CLI entry point for `python -m nutricraft` (delegates to `nutricraft.cli:main`)."""
from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
