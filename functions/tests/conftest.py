import os
import sys

_src = os.environ.get("LAMBDA_SRC") or os.path.join(os.path.dirname(__file__), "..", "src")
sys.path.insert(0, os.path.abspath(_src))
