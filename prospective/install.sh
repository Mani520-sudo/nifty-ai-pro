#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if (( EUID != 0 )); then echo 'Run with sudo on the personal Linux Mint laptop.' >&2; exit 1; fi
python3 -c 'import sys, platform; sys.exit(0 if sys.implementation.name == "cpython" and sys.version_info[:2] == (3,12) and platform.machine() == "x86_64" else "Requires CPython 3.12 on x86_64")'
command -v chronyc >/dev/null || { echo 'Chrony client required; review and install Chrony separately before deployment.' >&2; exit 1; }
unit=nifty-prospective.service
if systemctl is-active --quiet "$unit" || systemctl is-enabled --quiet "$unit"; then
    echo 'Stop and disable the existing recorder before updating.' >&2; exit 1
fi
install -d -m 0755 /opt/nifty-prospective/prospective /etc/nifty-prospective
python3 -m venv /opt/nifty-prospective/venv
/opt/nifty-prospective/venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements-prospective.txt
install -m 0644 prospective/*.py /opt/nifty-prospective/prospective/
install -m 0644 prospective/UPSTOX_LICENSE.txt requirements-prospective.txt /opt/nifty-prospective/
(cd /opt/nifty-prospective && venv/bin/python -m prospective.recorder --help >/dev/null)
install -m 0644 "prospective/$unit" "/etc/systemd/system/$unit"
install -m 0644 prospective/nifty-prospective-prune.{service,timer} prospective/nifty-prospective-provision.service /etc/systemd/system/
systemctl daemon-reload
echo 'Installed. Service activation requires independent review and local approval.'
