"""Keep the original source-only installer and regression imports working."""
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
try:
    from incfinder import installation
finally:
    sys.path.pop(0)

installation.ROOT = root
installation.CFG = root / "config"
installation.PINS = root / "requirements.txt"
sys.modules[__name__] = installation
