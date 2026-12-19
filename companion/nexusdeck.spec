# -*- mode: python ; coding: utf-8 -*-
# Construction du programme Windows : python -m PyInstaller --noconfirm --clean nexusdeck.spec
# Résultat : dist\NexusDeck\NexusDeck.exe (version « dossier » : démarrage rapide, moins de faux positifs antivirus)

a = Analysis(
    ['nexus_companion.py'],
    pathex=['.'],
    datas=[('../web', 'web'), ('nexus/scan_apps.ps1', '.'), ('nexus/pick_path.ps1', '.')],
    hiddenimports=['pystray._win32'],
    excludes=['tkinter', 'unittest', 'pydoc', 'test'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='NexusDeck',
    icon='nexus.ico',
    console=False,
    upx=False,
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name='NexusDeck', upx=False)
