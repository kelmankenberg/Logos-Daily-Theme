#!/bin/bash
set -euo pipefail

if (( $# > 2 )); then
  printf '%s\n' 'Usage: bash install.sh [HH:MM] [week|month|two-months|three-months]' >&2
  exit 1
fi

source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
target="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/kel.logos-daily-theme"

python3 -c 'from PIL import Image' || {
  printf '%s\n' 'Pillow is required. On Omarchy, install it with: omarchy pkg add python-pillow' >&2
  exit 1
}
command -v omarchy >/dev/null
if [[ -e "$target" || -L "$target" ]]; then
  printf 'Installation target already exists: %s\n' "$target" >&2
  exit 1
fi
omarchy plugin validate "$source_dir"
install -d "$target/i18n"
install -m 0644 "$source_dir/manifest.json" "$source_dir/BarWidget.qml" \
  "$source_dir/PlainText.qml" "$source_dir/TimePicker.qml" "$source_dir/Support.js" \
  "$source_dir/logos_daily_theme.py" "$source_dir/LICENSE" "$source_dir/README.md" "$target/"
install -m 0644 "$source_dir/i18n/en.json" "$target/i18n/"
python3 "$target/logos_daily_theme.py" configure --time "${1:-07:00}" \
  --retention "${2:-month}" --enabled true >/dev/null
omarchy-shell shell rescanPlugins
omarchy bar put kel.logos-daily-theme --section right
printf 'Installed Logos Daily Theme in %s\n' "$target"
