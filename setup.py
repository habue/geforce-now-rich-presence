import os
import platform

from setuptools import setup


APP = ["main.py"]
DATA_FILES = ["games_config_merged.json"]

# Build a native app for the architecture of the Python interpreter running
# this build. Set GFN_BUILD_ARCH explicitly in CI to verify the intended target.
TARGET_ARCH = os.environ.get("GFN_BUILD_ARCH", platform.machine()).lower()
CURRENT_ARCH = platform.machine().lower()

if TARGET_ARCH not in {"x86_64", "arm64"}:
    raise RuntimeError(
        f"Unsupported macOS architecture: {TARGET_ARCH}. "
        "Supported targets are x86_64 (Intel) and arm64 (Apple Silicon)."
    )

if TARGET_ARCH != CURRENT_ARCH:
    raise RuntimeError(
        f"GFN_BUILD_ARCH={TARGET_ARCH} does not match the current Python "
        f"process architecture ({CURRENT_ARCH}). Use a Python interpreter "
        "running natively for the target architecture."
    )

OPTIONS = {
    "argv_emulation": False,
    "arch": TARGET_ARCH,
    "plist": {
        # This tells macOS it's a top-bar-only utility (hides the dock icon).
        "LSUIElement": True,
    },
    "packages": ["src", "pypresence", "rumps"],
}

setup(
    app=APP,
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
