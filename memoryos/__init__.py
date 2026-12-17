"""MemoryOS (拾忆) — Long-lived, portable, model-agnostic personal AI memory OS."""

import os
import sys

if sys.platform == "win32":
    # Prevent Windows OpenMP duplicate libiomp5md.dll abort when FAISS and PyTorch (BGE-M3) coexist
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

__version__ = "0.2.0"
__all__ = ["__version__"]
