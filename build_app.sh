#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
PYTHON_ARCH="$("$PYTHON" -c 'import platform; print(platform.machine().lower())')"
TARGET_ARCH="${GFN_BUILD_ARCH:-$PYTHON_ARCH}"
BUILD_ENV="${GFN_BUILD_ENV:-.venv-build}"

case "$TARGET_ARCH" in
    x86_64|arm64) ;;
    *)
        echo "Unsupported target architecture: $TARGET_ARCH" >&2
        echo "Use x86_64 (Intel) or arm64 (Apple Silicon)." >&2
        exit 1
        ;;
esac

if [[ "$TARGET_ARCH" != "$PYTHON_ARCH" ]]; then
    echo "Build target ($TARGET_ARCH) does not match the Python architecture ($PYTHON_ARCH)." >&2
    echo "Run this script with a native Python interpreter for the target Mac." >&2
    exit 1
fi

echo "Preparing isolated build environment for macOS/$TARGET_ARCH..."

if [[ ! -x "$BUILD_ENV/bin/python" ]]; then
    "$PYTHON" -m venv "$BUILD_ENV"
fi

BUILD_PYTHON="$BUILD_ENV/bin/python"
BUILD_PYTHON_ARCH="$("$BUILD_PYTHON" -c 'import platform; print(platform.machine().lower())')"

if [[ "$BUILD_PYTHON_ARCH" != "$TARGET_ARCH" ]]; then
    echo "The existing build environment is $BUILD_PYTHON_ARCH, expected $TARGET_ARCH." >&2
    echo "Remove $BUILD_ENV and run the build again." >&2
    exit 1
fi

# Bootstrap the pinned build backend first. rumps uses the legacy bdist_wheel
# command while generating metadata, so wheel must exist before requirements
# are resolved with PEP 517 build isolation disabled.
"$BUILD_PYTHON" -m pip install --disable-pip-version-check "pip==26.3.1"
"$BUILD_PYTHON" -m pip install --disable-pip-version-check \
    "setuptools==84.2.1" "wheel==0.48.0" "packaging==26.4"
"$BUILD_PYTHON" -m pip install --disable-pip-version-check \
    --no-build-isolation -r requirements-build.txt
"$BUILD_PYTHON" -m pip check

rm -rf build dist
GFN_BUILD_ARCH="$TARGET_ARCH" "$BUILD_PYTHON" setup.py py2app

APP_PATH="dist/main.app"
if [[ ! -d "$APP_PATH" ]]; then
    echo "Build did not produce $APP_PATH" >&2
    exit 1
fi

APP_EXECUTABLE="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$APP_PATH/Contents/Info.plist")"
EXECUTABLE_PATH="$APP_PATH/Contents/MacOS/$APP_EXECUTABLE"
BUILT_ARCHS="$(lipo -archs "$EXECUTABLE_PATH")"

echo "Built executable architectures: $BUILT_ARCHS"
case " $BUILT_ARCHS " in
    *" $TARGET_ARCH "*)
        echo "Build completed: $APP_PATH ($TARGET_ARCH)"
        ;;
    *)
        echo "The app executable does not contain the requested $TARGET_ARCH architecture." >&2
        exit 1
        ;;
esac
