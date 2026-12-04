#!/usr/bin/env bash
set -eu
systemctl show nifty-prospective.service nifty-prospective-prune.timer \
  --property=Id,LoadState,UnitFileState,ActiveState,SubState,Result,ExecMainStatus
