#!/bin/bash
set -euo pipefail

APP_NAME="ATVFront"
OUT_DIR="dist/${APP_NAME}"
ZIP_FILE="dist/${APP_NAME}.zip"

rm -rf "$OUT_DIR" "$ZIP_FILE"
mkdir -p "$OUT_DIR"

cp main.py adb_client.py config.py discovery.py host_selector.py musiccast.py gamepad.py i18n.py "$OUT_DIR/"
cp background.png android.svg "$OUT_DIR/"
cp requirements.txt "$OUT_DIR/"
cp README.md "$OUT_DIR/"
cp -r locale "$OUT_DIR/"
for po in "$OUT_DIR"/locale/*/LC_MESSAGES/*.po; do
    msgfmt "$po" -o "${po%.po}.mo"
done
find "$OUT_DIR/locale" -name "*.po" -delete

pip install --target "$OUT_DIR/_vendor" pure-python-adb 2>&1 | tail -1
rm -rf "$OUT_DIR/_vendor/bin"
find "$OUT_DIR/_vendor" -name "*.dist-info" -type d -exec rm -rf {} + 2>/dev/null || true
find "$OUT_DIR/_vendor" -name "test*" -type d -exec rm -rf {} + 2>/dev/null || true
find "$OUT_DIR/_vendor" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true

(cd dist && zip -r "${APP_NAME}.zip" "${APP_NAME}")

echo "Done: $ZIP_FILE"
ls -lh "$ZIP_FILE"
