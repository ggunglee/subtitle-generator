# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:\\Users\\admin\\Desktop\\코딩 모음\\자막 생성기\\run_app.py'],
    pathex=['C:\\Users\\admin\\Desktop\\코딩 모음\\자막 생성기\\src'],
    binaries=[],
    datas=[('C:\\Users\\admin\\Desktop\\코딩 모음\\자막 생성기\\fonts', 'fonts'), ('C:\\Users\\admin\\Desktop\\코딩 모음\\자막 생성기\\build_assets\\design', 'design'), ('C:\\Users\\admin\\Desktop\\코딩 모음\\자막 생성기\\config.json', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='YouTube Subtitle Translator',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:\\Users\\admin\\Desktop\\코딩 모음\\자막 생성기\\build_assets\\app_icon.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='YouTube Subtitle Translator',
)
