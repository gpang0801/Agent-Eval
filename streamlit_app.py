"""이전 실행 경로. 화면은 src/app/main.py에 있다.

streamlit run src/app/main.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
import app.main  # noqa: F401
