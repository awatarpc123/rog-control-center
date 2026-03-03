#!/bin/bash
set -euo pipefail

echo "=== ROG Control Center — Uninstaller ==="
echo ""

sudo rm -fv /usr/local/bin/rog-cc-helper
sudo rm -fv /usr/local/bin/rog-control-center
sudo rm -fv /usr/share/polkit-1/actions/com.github.rog-control-center.policy
sudo rm -fv /etc/polkit-1/rules.d/99-rog-control-center.rules

sudo systemctl disable --now rog-control-center.service 2>/dev/null || true
sudo rm -fv /etc/systemd/system/rog-control-center.service
sudo systemctl daemon-reload

rm -fv "$HOME/.local/share/applications/rog-control-center.desktop"

echo ""
echo "Uninstalled. Persisted settings in /etc/rog-control-center/ were kept."
echo "To remove them: sudo rm -rf /etc/rog-control-center"
