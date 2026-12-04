#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if (( EUID != 0 )); then echo 'Run with sudo on the personal Linux Mint laptop.' >&2; exit 1; fi
unit=nifty-prospective.service
if systemctl is-active --quiet "$unit" || systemctl is-enabled --quiet "$unit"; then
    echo 'Stop and disable the existing recorder before updating.' >&2; exit 1
fi
install -d -m 0755 /opt/nifty-prospective/prospective /etc/nifty-prospective
python3 -m venv /opt/nifty-prospective/venv
/opt/nifty-prospective/venv/bin/python -m pip install -r requirements-prospective.txt
install -m 0644 prospective/*.py /opt/nifty-prospective/prospective/
(cd /opt/nifty-prospective && venv/bin/python -m prospective.recorder --help >/dev/null)
install -m 0644 "prospective/$unit" "/etc/systemd/system/$unit"
install -m 0644 prospective/nifty-prospective-prune.{service,timer} /etc/systemd/system/
systemctl daemon-reload
echo 'Installed. Service activation requires independent review and local approval.'
