# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for standalone Windows MemoryOS.exe (PyInstaller + Edge WebView2 + System Tray)
# Build: pyinstaller desktop/MemoryOS.spec --noconfirm

from pathlib import Path

ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "desktop" / "memoryos_desktop.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / "frontend" / "dist"), "frontend_dist"),
        (str(ROOT / "memoryos" / "storage" / "migrations"), "memoryos/storage/migrations"),
        (str(ROOT / "desktop" / "shiyi.ico"), "."),
    ],
    hiddenimports=[
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        "keyring.backends.Windows",
        "faiss",
        "rank_bm25",
        "webview",
        "pystray",
        "PIL",
        "psutil",
        "docx",
        "multipart",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "torch",
        "torchvision",
        "torchaudio",
        "tensorflow",
        "transformers",
        "sentence_transformers",
        "huggingface_hub",
        "matplotlib",
        "scipy",
        "pandas",
        "pyarrow",
        "dask",
        "distributed",
        "numba",
        "llvmlite",
        "sklearn",
        "sympy",
        "nltk",
        "spacy",
        "cv2",
        "IPython",
        "jupyter",
        "notebook",
        "ipykernel",
        "zmq",
        "PyQt5",
        "PyQt6",
        "PySide2",
        "PySide6",
        "qtpy",
        "tkinter",
        "bokeh",
        "black",
        "yapf",
        "pytest",
        "playwright",
        "langchain",
        "langsmith",
        "openai",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MemoryOS",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ROOT / "desktop" / "shiyi.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="MemoryOS",
)
