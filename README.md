# ROG Control Center

Native hardware management tool for ASUS ROG laptops running Arch Linux + KDE Plasma.

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![Qt](https://img.shields.io/badge/PyQt6-GUI-green)
![Arch](https://img.shields.io/badge/Arch_Linux-KDE_Plasma-1793D1)

## Features

| Feature | Description |
|---|---|
| **Battery** | Charge limit (80% longevity / 100% full) |
| **Thermal** | Profile switching (Silent / Balanced / Turbo) |
| **GPU** | NVIDIA dGPU toggle (ON/OFF for power savings) |
| **CPU Power** | SPL/SPPT power limits (5-125W) |
| **Fans** | Custom fan curves with visual editor (8 points, CPU + GPU) |
| **Display** | Panel overdrive toggle |
| **Misc** | Boot sound toggle |
| **Monitoring** | Real-time temps, fan RPM, power draw |
| **System Tray** | Quick access to common settings |
| **CLI** | Full control from command line |
| **Boot Persistence** | All settings restored on reboot via systemd |

## Requirements

- Arch Linux with KDE Plasma
- ASUS ROG laptop with `asus_nb_wmi` kernel module
- Python 3.10+

## Installation

```bash
git clone https://github.com/YOUR_USER/rog-control-center.git
cd rog-control-center
chmod +x install.sh
./install.sh
```

The installer handles everything: dependencies, binaries, polkit, systemd, KDE menu entry.

## Usage

### GUI
```bash
rog-control-center
```
Also available in KDE Application Menu → System → ROG Control Center.

### CLI
```bash
# Show all current values
rog-control-center --status

# Set battery charge limit
rog-control-center --set battery-limit 80

# Set thermal profile (0=balanced, 1=turbo, 2=silent)
rog-control-center --set thermal-policy 2

# Toggle NVIDIA dGPU (0=on, 1=off)
rog-control-center --set dgpu-disable 1

# Set CPU power limits
rog-control-center --set ppt-pl1 35
rog-control-center --set ppt-pl2 45
```

## Architecture

```
rog-control-center (PyQt6 GUI / CLI)
        │
        ▼ pkexec
rog-cc-helper (bash, runs as root)
        │
        ▼ writes to
/sys/devices/platform/asus-nb-wmi/*
/sys/class/power_supply/BAT0/*
/sys/class/hwmon/hwmon*/
        │
        ▼ persists to
/etc/rog-control-center/settings.conf
        │
        ▼ restored on boot by
rog-control-center.service (systemd oneshot)
```

## Supported Hardware

Tested on:
- ASUS ROG Strix G713IM (AMD Ryzen + NVIDIA)

Should work on most ASUS ROG/TUF laptops with `asus_nb_wmi` kernel module.

## Uninstall

```bash
./uninstall.sh
```

## License

MIT
