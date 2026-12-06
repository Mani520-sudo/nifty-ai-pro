#!/usr/bin/env bash
# One-shot local runner for the fixed synthetic research suite. No token,
# installation, automatic code update, acquisition, trading or external AI.
set -euo pipefail
umask 077
if [[ $# != 1 || ! "$1" =~ ^[0-9a-f]{40}$ ]]; then
  echo "Usage: bash run_research_candidate.sh <exact candidate commit>" >&2
  exit 2
fi
expected="$1"
if [[ "$(id -u)" = 0 ]]; then echo 'Never run as root' >&2; exit 2; fi
for cmd in /usr/bin/git /usr/bin/bwrap /usr/bin/tar; do
  [[ -x "$cmd" ]] || { echo "Missing $cmd; no changes made." >&2; exit 2; }
done
py=""
for candidate in "$HOME/nifty-combined-validation.dlL4Si/venv/bin/python" "$HOME/nifty-ai-pro/.venv/bin/python"; do
  if [[ -x "$candidate" ]]; then
    if "$candidate" -c 'import numpy,pandas,sklearn' >/dev/null 2>&1; then
      py="$candidate"
      break
    fi
  fi
done
[[ -n "$py" ]] || { echo 'Existing Python environment not found; no packages installed.' >&2; exit 2; }
venv="$(dirname "$(dirname "$py")")"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/git" "$tmp/home" "$tmp/work"
g() {
  env -i PATH=/usr/bin:/bin HOME="$tmp/home" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 LC_ALL=C \
    /usr/bin/git -c core.hooksPath=/dev/null -c protocol.file.allow=never -C "$tmp/git" "$@"
}
g init -q
g fetch -q --no-tags --depth=1 https://github.com/Mani520-sudo/nifty-ai-pro.git refs/heads/candidate/research-021-023
actual="$(g rev-parse FETCH_HEAD)"
[[ "$actual" = "$expected" ]] || { echo "Candidate moved; expected $expected got $actual" >&2; exit 2; }
g archive "$actual" | /usr/bin/tar -x -C "$tmp/work" --no-same-owner --no-same-permissions
echo "CANDIDATE_COMMIT=$actual"
echo "PYTHON=$py"
# Retain the current user and a read-only source tree, without network,
# host home, token or private warehouse fixtures.
sandbox=(/usr/bin/bwrap --unshare-all --die-with-parent --new-session --cap-drop ALL
  --clearenv --ro-bind /usr /usr --proc /proc --dev /dev --tmpfs /tmp --dir /etc
  --ro-bind "$venv" "$venv" --ro-bind "$tmp/work" /work --chdir /work
  --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv PYTHONPATH /work:/work/tests
  --setenv PYTHONDONTWRITEBYTECODE 1 --setenv PYTHONPYCACHEPREFIX /tmp/pycache
  --setenv LC_ALL C.UTF-8 --setenv TZ UTC
  --setenv OMP_NUM_THREADS 1 --setenv OPENBLAS_NUM_THREADS 1 --setenv MKL_NUM_THREADS 1)
for p in /bin /lib /lib64 /sbin; do
  if [[ -L "$p" ]]; then sandbox+=(--symlink "$(readlink "$p")" "$p")
  elif [[ -e "$p" ]]; then sandbox+=(--ro-bind "$p" "$p")
  fi
done
for p in /etc/ld.so.cache /etc/passwd /etc/group; do
  if [[ -f "$p" ]]; then sandbox+=(--ro-bind "$p" "$p"); fi
done
host_net="$(stat -Lc '%i' /proc/self/ns/net)"
# Fail closed before importing project code. Verify every locked dependency.
timeout 60 "${sandbox[@]}" -- "$py" -B - "$host_net" "$HOME/.local/state/nifty-mint-bridge/token" <<'PY'
import importlib.metadata as md
import os, pathlib, sys
assert os.stat('/proc/self/ns/net').st_ino != int(sys.argv[1]), 'network namespace not isolated'
assert not pathlib.Path(sys.argv[2]).exists(), 'host bridge token visible'
bad=[]
for line in pathlib.Path('requirements.lock').read_text().splitlines():
    if not line or line.startswith('#'):
        continue
    name,want=line.split('==',1)
    try: actual=md.version(name)
    except md.PackageNotFoundError: actual='missing'
    print(f'{name}: {actual}')
    if actual!=want: bad.append((name,want,actual))
if bad: raise SystemExit(f'LOCK_MISMATCH={bad}')
print('LOCK_OK')
PY
timeout 60 "${sandbox[@]}" -- "$py" -B -m py_compile research_preprocess.py research_models.py research_experiment.py tests/test_research_preprocess.py tests/test_research_models.py tests/test_research_experiment.py
echo 'COMPILE_OK'
# Fixed module allowlist. Do not discover acquisition or other test modules.
timeout 600 "${sandbox[@]}" -- "$py" -B -W default -m unittest -v \
  test_research_experiment test_research_models test_research_preprocess \
  test_research_evaluation test_research_dataset test_research_multiframe_integration \
  test_research_regime_integration test_research_volatility_integration \
  test_research_trend_integration test_research_shape_integration test_research_outcomes \
  test_research_integration test_candle_features test_candle_patterns \
  test_trend_features test_volatility_features test_regime_features \
  test_multiframe_features test_level_features test_external_context_features
echo 'LOCAL_TEST_COMMAND_COMPLETED'
