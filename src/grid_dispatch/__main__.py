"""Module entrypoint: python3 -m grid_dispatch."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
