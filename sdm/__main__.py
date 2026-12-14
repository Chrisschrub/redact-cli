"""Allow ``python -m sdm`` to behave like the ``sdm`` console script."""

from __future__ import annotations

from .cli import main

if __name__ == "__main__":
    main()
