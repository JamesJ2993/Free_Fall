# PyInstaller build recipe: `pyinstaller --noconfirm freefall.spec`
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [], [], []
for package in ("faster_whisper", "ctranslate2", "onnxruntime", "tokenizers"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h
hiddenimports += ["pynput.keyboard._win32", "pynput.mouse._win32", "win32com.client", "pythoncom"]

a = Analysis(
    ["launcher.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["matplotlib", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Freefall",
    console=False,
    icon=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Freefall")
