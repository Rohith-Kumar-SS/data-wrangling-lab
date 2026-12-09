"""Start PDF Press from any folder: python D:\\PDF-Studio\\run.py [--port 8590]"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from app.server import main  # noqa: E402

main()
