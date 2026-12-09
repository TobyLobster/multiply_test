#!/usr/bin/env python3
"""Test and compare 6502 multiply routines. See './mt --help'."""
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent

# Plotting needs matplotlib: use the project's virtual environment if there is one
venv_python = root / ".venv" / "bin" / "python"
if venv_python.exists() and sys.prefix == sys.base_prefix and not os.environ.get("MT_NO_VENV"):
    os.execv(venv_python, [str(venv_python), __file__, *sys.argv[1:]])

sys.path.insert(0, str(root))
from tools.cli import main

sys.exit(main())
