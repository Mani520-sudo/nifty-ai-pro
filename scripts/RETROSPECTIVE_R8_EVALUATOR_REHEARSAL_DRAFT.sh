#!/bin/bash
# REVIEW DRAFT ONLY. No production installation or data access.
# Do not run until separately approved for the exact bytes.
set -euo pipefail
umask 077
test "$(id -u)" != 0
test "$(id -u nifty-evaluator)" = 997
test "$(id -g nifty-evaluator)" = 986
test "$(id -G nifty-evaluator)" = 986
WORK=$(mktemp -d)
STAGE=
cleanup() {
    if [[ "$STAGE" =~ ^/run/nifty-r8-generated\.[A-Za-z0-9]{8}$ ]]; then
        sudo -n /usr/bin/rm -rf -- "$STAGE"
    fi
    /usr/bin/rm -rf -- "$WORK"
}
trap cleanup EXIT
git clone --quiet --depth 1 --branch candidate/retrospective-release-r8 \
    https://github.com/Mani520-sudo/nifty-ai-pro.git "$WORK/repo"
cd "$WORK/repo"
test "$(git rev-parse HEAD)" = 8b09e3aeae27b43c69114dcd60fffa855a187fcb
cat > "$WORK/pins" <<'PINS'
a2a8a130b977a22a37c8b941ef9b35ef8c7c2362284b1327e4167cbe4fac1e3e  retrospective_fixture_launch.py
e5a0a4eda3787fa2948aa1cc20e279c10cd41c59d5ae1e31ba52cda605923cfb  retrospective_full_inspection.py
e74cf1869f21c73150ceb8e81e352f3961d4b14ce5c136f9d74498426799abae  retrospective_fullsize_fixture.py
df2465ebea6b83b01e29c10aaabb439a43554f77cffa60fec8398be230014dd8  retrospective_inspection.py
37163d4645201cafa13b91fd8ac814d191ecfe75bd7eb75960b6fd6dd3c2605c  retrospective_journal.py
7c5fb6e6542703499e6c000bf50ac4f193a93de5527f0e60ef62be6b64bb5284  retrospective_launcher.py
95987e8efc95dee7a33cfae826adc199cab2229a56a83161e35d1c11b7e3b796  retrospective_mount_core_rehearsal.py
d194b1e1eff2226f6ee219a47a4bbed236b5e721dc4a0d7a4d4d2404850ace25  retrospective_mount_core.py
e194d1f8fc3d15ffd4f3477ec4f7b3b424778ab3a301042d45ad559d96d70115  retrospective_production_inspection.py
f1ec2d30189753f515938a43e46a404ed1b1ead1884679a72482c6069dfabf1d  retrospective_projection_plan.py
a0525f4ef3e615c913b21b4090e3248705a6234a9af2293a8d8a7455629da664  retrospective_projection.py
0dad83b951a80533610c626a2e43b9e08b74665aceec8da0933fac63dac1e363  retrospective_sandbox_probe.py
5c3f93ed40b0891d155deae70108032b826af1d25b9369f7d1ceee352db08da1  retrospective_storage.py
08c646e7fc0da6efee70e57308973944a1fae4706d8a6f3eea15d5ae1bfa595d  tests/test_retrospective_full_inspection.py
PINS
/usr/bin/sha256sum --strict --check "$WORK/pins"
# Recheck runtime exact reviewed binary pins before any evaluator execution.
printf '%s\n' \
    '6aadb2fdb67d93edade833a074619e6be6b060d25ef47b0cebb6f0aa952bd410  /usr/bin/python3' \
    'e318903862396f96de3df57264e0158682b952fd3fb53ac23d876413e7b30f71  /usr/bin/bwrap' \
    | /usr/bin/sha256sum --strict --check
test "$(stat -Lc '%u:%g:%a' /usr/bin/python3)" = 0:0:755
test "$(stat -Lc '%u:%g:%a' /usr/bin/bwrap)" = 0:0:755
test "$(stat -Lc '%u:%g:%a' /run)" = 0:0:755
test "$(readlink -f /run)" = /run
sudo -v
STAGE=$(sudo -n /usr/bin/mktemp -d /run/nifty-r8-generated.XXXXXXXX)
[[ "$STAGE" =~ ^/run/nifty-r8-generated\.[A-Za-z0-9]{8}$ ]]
sudo -n /usr/bin/install -d -o root -g root -m 0755 "$STAGE/tests"
while read -r digest file; do
    sudo -n /usr/bin/install -o root -g root -m 0444 -- "$file" "$STAGE/$file"
done < "$WORK/pins"
sudo -n /usr/bin/chmod 0755 "$STAGE"
(
    cd "$STAGE"
    /usr/bin/sha256sum --strict --check "$WORK/pins"
    /usr/bin/python3 -I -S -B - "$STAGE" "$WORK/pins" <<'PY'
from pathlib import Path
import os,stat,sys
root=Path(sys.argv[1])
files={line.split()[1] for line in Path(sys.argv[2]).read_text().splitlines()}
assert root.resolve(strict=True)==root
for d in (Path('/'),Path('/run'),root,root/'tests'):
    s=d.lstat()
    assert stat.S_ISDIR(s.st_mode) and s.st_uid==s.st_gid==0 and not s.st_mode&0o022
assert {str(p.relative_to(root)) for p in root.rglob('*')}==files|{'tests'}
for name in files:
    s=(root/name).lstat()
    assert stat.S_ISREG(s.st_mode) and s.st_uid==s.st_gid==0
    assert s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o444
print('EXACT GENERATED REHEARSAL CODE: PASS')
PY
)
cd /
# Existing reviewed generated-only entry point; no caller data paths.
sudo -n -u nifty-evaluator -g nifty-evaluator /usr/bin/env -i \
    PATH=/usr/bin:/bin LC_ALL=C \
    /usr/bin/python3 -I -S -B "$STAGE/retrospective_mount_core_rehearsal.py"
echo "EVALUATOR GENERATED REHEARSAL COMMAND COMPLETE"
