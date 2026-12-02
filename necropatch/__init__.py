"""Local migration workbench."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if (ROOT / ".deps").is_dir():
    sys.path.append(str(ROOT / ".deps"))
