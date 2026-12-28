"""Compatibility entry point for `python -m hea.core`."""
from hea.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
