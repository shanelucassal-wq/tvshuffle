"""`python -m app` : apply migrations, load reference data and serve on the LAN."""

import argparse
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parent.parent


def migrate() -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the TVShuffle backend")
    parser.add_argument("--host", default="0.0.0.0", help="0.0.0.0 makes it reachable from TVs on your home network")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--migrate-only", action="store_true")
    args = parser.parse_args()
    migrate()
    if not args.migrate_only:
        uvicorn.run("app.main:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
