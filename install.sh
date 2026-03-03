#!/bin/bash
# ROG Control Center — installer for Arch Linux / ASUS ROG laptops
set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BOLD='\033[1m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

info()  { echo -e "${GREEN}[+]${NC} $*"; }
warn()  { echo -e "${YELLOW}[!]${NC} $*"; }
error() { echo -e "${RED}[x]${NC} $*" >&2; }

echo -e "${BOLD}=== ROG Control Center — Installer ===${NC}"
echo ""

# --- Pre-checks ---
if [ "$(id -u)" -eq 0 ]; then
    error "Do not run as root. The script will use sudo when needed."
    exit 1
fi

if [ ! -d /sys/devices/platform/asus-nb-wmi ]; then
    error "asus-nb-wmi platform not found. This tool is for ASUS ROG laptops only."
    exit 1
fi

info "Detected: $(cat /sys/class/dmi/id/sys_vendor) $(cat /sys/class/dmi/id/product_name)"

# --- Install dependencies ---
if ! python3 -c "import PyQt6" 2>/dev/null; then
    info "Installing python-pyqt6..."
    sudo pacman -S --needed --noconfirm python-pyqt6
else
    info "python-pyqt6 already installed"
fi

# --- Install binaries ---
info "Installing rog-cc-helper -> /usr/local/bin/"
sudo install -m 755 "$SCRIPT_DIR/rog-cc-helper" /usr/local/bin/rog-cc-helper

info "Installing rog-control-center -> /usr/local/bin/"
sudo install -m 755 "$SCRIPT_DIR/rog-control-center.py" /usr/local/bin/rog-control-center

# --- Polkit ---
info "Installing polkit policy..."
sudo install -m 644 "$SCRIPT_DIR/com.github.rog-control-center.policy" \
    /usr/share/polkit-1/actions/com.github.rog-control-center.policy

info "Installing polkit rules (passwordless for wheel)..."
sudo install -m 644 "$SCRIPT_DIR/99-rog-control-center.rules" \
    /etc/polkit-1/rules.d/99-rog-control-center.rules

# --- Systemd ---
info "Installing systemd service..."
sudo install -m 644 "$SCRIPT_DIR/rog-control-center.service" \
    /etc/systemd/system/rog-control-center.service
sudo systemctl daemon-reload
sudo systemctl enable rog-control-center.service
info "rog-control-center.service enabled (restores settings on boot)"

# --- Create persist dir ---
sudo mkdir -p /etc/rog-control-center

# --- Desktop entry ---
info "Installing KDE menu entry..."
install -Dm 644 "$SCRIPT_DIR/rog-control-center.desktop" \
    "$HOME/.local/share/applications/rog-control-center.desktop"
update-desktop-database "$HOME/.local/share/applications/" 2>/dev/null || true

# --- Remove old battery-limit-app if present ---
if [ -f /usr/local/bin/battery-limit-app ]; then
    warn "Removing old battery-limit-app (replaced by ROG Control Center)..."
    sudo rm -f /usr/local/bin/battery-limit-app
    sudo rm -f /usr/local/bin/set-battery-limit
    sudo rm -f /etc/systemd/system/battery-threshold.service
    sudo rm -f /usr/share/polkit-1/actions/com.github.battery-limit.policy
    sudo rm -f /etc/polkit-1/rules.d/99-battery-threshold.rules
    rm -f "$HOME/.local/share/applications/battery-limit.desktop"
    sudo systemctl daemon-reload
fi

echo ""
echo -e "${GREEN}${BOLD}Installation complete!${NC}"
echo ""
echo "  Usage:"
echo "    GUI:     rog-control-center"
echo "    Status:  rog-control-center --status"
echo "    CLI:     rog-control-center --set battery-limit 80"
echo "             rog-control-center --set thermal-policy 2   (silent)"
echo "             rog-control-center --set dgpu-disable 1     (GPU off)"
echo ""
echo "  The app is now in your KDE application menu."
echo "  Settings are automatically restored on boot."
