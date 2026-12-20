"""Module entrypoint for python3 -m cyber_pmo_agent."""

import sys
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
