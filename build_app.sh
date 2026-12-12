#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
PYTHON_ARCH="$("$PYTHON" -c 'import platform; print(platform.machine().lower())')"
TARGET_ARCH="${GFN_BUILD_ARCH:-$PYTHON_ARCH}"

case "$TARGET_ARCH" in
    x86_64|arm64)
        ;;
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

echo "Building GeForce NOW Rich Presence for macOS/$TARGET_ARCH..."

# Install the app's runtime dependencies and the bundler into this Python
# environment. pip selects wheels matching the active interpreter architecture.
"$PYTHON" -m pip install --upgrade pip setuptools wheel
"$PYTHON" -m pip install --upgrade py2app rumps pypresence

rm -rf build dist

GFN_BUILD_ARCH="$TARGET_ARCH" "$PYTHON" setup.py py2app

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
