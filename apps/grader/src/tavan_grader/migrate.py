"""``python -m tavan_grader.migrate upgrade head`` (the Argo CD PreSync Job and tests)."""

import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config


def config(url: str | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url or os.environ["TAVAN_GRADER_DATABASE_URL"])
    return cfg


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    action, target = ([*args, "head"] if len(args) == 1 else args or ["upgrade", "head"])[:2]
    if action == "upgrade":
        command.upgrade(config(), target)
    elif action == "downgrade":
        command.downgrade(config(), target)
    else:
        raise SystemExit(f"unknown action {action}")


if __name__ == "__main__":
    main()
