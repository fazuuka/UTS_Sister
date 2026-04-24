from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn

try:
    from .app import create_app
except ImportError:
    # Support direct execution: python main.py from inside src/
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    from src.app import create_app


def main() -> None:
    port = int(os.getenv("PORT", "8080"))
    app = create_app()
    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
