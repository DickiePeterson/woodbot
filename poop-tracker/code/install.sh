#!/usr/bin/env bash
set -euo pipefail

BOT="$HOME/poop-tracker"
UNIT_DIR="$HOME/.config/systemd/user"

mkdir -p "$BOT/inbox" "$BOT/snaps" "$BOT/spool" "$BOT/processed" "$UNIT_DIR"

cp poop_tracker.py "$BOT/"
if [ ! -e "$BOT/config.json" ]; then
  cp config.json "$BOT/config.json"
  echo "Installed config.json"
else
  echo "Kept existing $BOT/config.json"
fi
chmod 755 "$BOT/poop_tracker.py"

install -m 644 poop-tracker.service "$UNIT_DIR/poop-tracker.service"
systemctl --user daemon-reload
systemctl --user enable --now poop-tracker.service
sleep 3

systemctl --user status poop-tracker.service --no-pager 2>&1 | head -n 12 || true

if [ -e "$HOME/kindling/.reolink_cred" ]; then
  echo "NVR-LEG: credential file present (contents not shown) — yardbot snapshots can feed the tracker inbox"
else
  echo "NVR-LEG: awaiting credential file ~/kindling/.reolink_cred — tracker runs on staged snapshots until then"
fi
