"""Backward-compatible wrapper forwarding to examples/reproduce_figures.py."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("reproduce_figures.py")), run_name="__main__")
