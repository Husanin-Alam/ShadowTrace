"""Allow running ShadowTrace as ``python -m shadowtrace``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
