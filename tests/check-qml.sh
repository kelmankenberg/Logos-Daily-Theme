#!/bin/bash
set -euo pipefail

tests=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
work=$(mktemp -d)
cleanup() {
  find "$work" -maxdepth 1 -type l -delete
  rmdir "$work"
}
trap cleanup EXIT

for item in "${OMARCHY_PATH:-/usr/share/omarchy}"/shell/*; do
  [[ $(basename "$item") == shell.qml ]] || ln -s "$item" "$work/"
done
ln -s "$tests/qml-shell.qml" "$work/shell.qml"

output=$(LOGOS_QML_TEST="$tests/${1:-TimePickerChecks.qml}" LOGOS_QML_PLUGIN_DIR="$(dirname "$tests")" \
  QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}" QT_QUICK_BACKEND=software QT_QPA_PLATFORMTHEME= QT_STYLE_OVERRIDE= \
  timeout 15 quickshell -p "$work" --no-color 2>&1) || {
  printf '%s\n' "$output"
  exit 1
}
printf '%s\n' "$output"
grep -q QML_CHECKS_PASS <<<"$output"
if grep -qE 'QML_CHECKS_FAIL|TypeError:|ReferenceError:' <<<"$output"; then
  exit 1
fi
