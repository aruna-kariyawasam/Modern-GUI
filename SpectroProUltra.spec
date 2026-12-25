# Build with:  pyinstaller SpectroProUltra.spec --noconfirm
a = Analysis(
    ["main_application.py"],
    datas=[("Icons/ui", "Icons/ui"), ("Icons/letter-s.png", "Icons")],
    excludes=["tkinter", "matplotlib", "scipy", "pandas", "IPython"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="SpectroProUltra", console=False)
