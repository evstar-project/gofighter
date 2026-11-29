# -*- mode: python ; coding: utf-8 -*-
"""Спека PyInstaller: сборка gofighter в переносимую папку для Windows.

Сборка (локально или в CI, из корня репозитория):
    pip install -e ".[net]" pyinstaller
    pyinstaller gofighter.spec
Результат: dist/gofighter/ (onedir — exe + DLL рядом, без самораспаковки).
"""

import os
import tomllib

from PyInstaller.utils.hooks import collect_all

block_cipher = None


def _version() -> str:
    with open("pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["version"]


def _version_info(path: str, version: str) -> None:
    # VSVersionInfo: в свойствах exe Windows показывает осмысленные
    # ProductName/CompanyName вместо пустых полей.
    nums = (version.split(".") + ["0", "0", "0"])[:4]
    v = ", ".join(nums)
    text = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({v}),
    prodvers=({v}),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          "040904B0",
          [
            StringStruct("CompanyName", "evstar"),
            StringStruct("FileDescription", "gofighter - trener Go"),
            StringStruct("FileVersion", "{version}"),
            StringStruct("InternalName", "gofighter"),
            StringStruct("LegalCopyright", "MIT License - evstar"),
            StringStruct("OriginalFilename", "gofighter.exe"),
            StringStruct("ProductName", "gofighter - Go trainer"),
            StringStruct("ProductVersion", "{version}"),
          ]
        )
      ]
    ),
    VarFileInfo([VarStruct("Translation", [1033, 1200])])
  ]
)
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


# pygame: шрифт freesansbold.ttf ищется рядом с пакетом (ui/theme.py);
# aiortc/av/pylibsrtp: нативные зависимости P2P-режима, без collect_all
# PyInstaller часто не подхватывает их скрытые импорты и DLL.
datas, binaries, hiddenimports = [], [], []
for package in ("pygame", "aiortc", "av", "pylibsrtp"):
    pkg_bins, pkg_datas, pkg_hidden = collect_all(package)
    binaries += pkg_bins
    datas += pkg_datas
    hiddenimports += pkg_hidden

version = _version()
os.makedirs("build", exist_ok=True)
version_info_path = os.path.join("build", "version_info.txt")
_version_info(version_info_path, version)

# __main__.py использует относительный импорт (from .ui.app import main), который
# ломается, когда PyInstaller запускает файл как верхнеуровневый скрипт —
# поэтому точкой входа сборки служит сгенерированный обёртка с абсолютным импортом.
launcher_path = os.path.join("build", "_launcher.py")
with open(launcher_path, "w", encoding="utf-8") as f:
    f.write("from gofighter.ui.app import main\n\nmain()\n")

a = Analysis(
    [launcher_path],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="gofighter",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    version=version_info_path,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="gofighter",
)
