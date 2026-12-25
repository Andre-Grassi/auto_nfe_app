"""Entrada da linha de comando `autonfe`. A do app é main.py."""

import sys

import utils.compat  # noqa: F401  (antes de tudo que use undetected_chromedriver)

from cli.main import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
