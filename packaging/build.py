"""Build the hand-out versions of Homenet (home network check-up, a project of nDessk), including the browser window.

    python3 packaging/build.py          # dist/homenet.pyz  (Mac and Linux: run with `python3 homenet.pyz`)
    python3 packaging/build.py --exe    # a single program for THIS operating system, via PyInstaller
                                        #   Windows -> dist/Homenet.exe   macOS -> dist/Homenet   Linux -> dist/Homenet
                                        #   (Windows and macOS builds carry the nDessk square logo as their icon)

PyInstaller can't cross-build: make the Windows .exe on a Windows PC (or with the GitHub Actions workflow in .github/workflows).
"""
import os
import shutil
import sys
import tempfile
import zipapp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
SRC = os.path.join(ROOT, "homenet.py")
ASSETS = os.path.join(ROOT, "assets")
GUI = os.path.join(ROOT, "homenet_gui.py")  # the browser window; rebuild its page with packaging/build_gui.py


def build_pyz():
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(SRC, os.path.join(tmp, "homenet.py"))
        shutil.copy(GUI, os.path.join(tmp, "homenet_gui.py"))
        with open(os.path.join(tmp, "__main__.py"), "w") as fh:
            fh.write("import runpy\nrunpy.run_module('homenet', run_name='__main__')\n")
        os.makedirs(DIST, exist_ok=True)
        out = os.path.join(DIST, "homenet.pyz")
        zipapp.create_archive(tmp, out, interpreter="/usr/bin/env python3")
    os.chmod(out, 0o755)
    shutil.copy(os.path.join(ROOT, "install.sh"), os.path.join(DIST, "install.sh"))  # Mac/Linux: sh install.sh
    shutil.copytree(ASSETS, os.path.join(DIST, "assets"), dirs_exist_ok=True)  # nDessk square logo + icons
    os.chmod(os.path.join(DIST, "install.sh"), 0o755)
    print("built", out, "(+ install.sh)")


def build_exe():
    try:
        import PyInstaller.__main__ as pyi
    except ImportError:
        sys.exit("PyInstaller isn't installed: python3 -m pip install pyinstaller")
    work = tempfile.mkdtemp()
    args = [SRC, "--onefile", "--console", "--name", "Homenet", "--distpath", DIST,
            "--paths", ROOT, "--hidden-import", "homenet_gui",
            "--workpath", work, "--specpath", work, "--noconfirm", "--clean"]
    if sys.platform == "win32":
        args += ["--icon", os.path.join(ASSETS, "homenet.ico")]
    elif sys.platform == "darwin" and os.path.exists(os.path.join(ASSETS, "homenet.icns")):
        args += ["--icon", os.path.join(ASSETS, "homenet.icns")]
    pyi.run(args)
    shutil.rmtree(work, ignore_errors=True)
    print("built", os.path.join(DIST, "Homenet" + (".exe" if os.name == "nt" else "")))


if __name__ == "__main__":
    build_exe() if "--exe" in sys.argv else build_pyz()
