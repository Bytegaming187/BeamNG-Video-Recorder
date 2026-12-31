"""Starts the program. Python runs isolated (-I), so its folder has to be added here."""
import runpy
import sys
from pathlib import Path

folder = Path(__file__).resolve().parent
sys.path.insert(0, str(folder))
runpy.run_path(str(folder / "videorekorder.py"), run_name="__main__")
