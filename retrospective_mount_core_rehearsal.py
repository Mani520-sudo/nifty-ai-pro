#!/usr/bin/env python3
"""Run the same candidate core on a fresh artificial full-size fixture only."""
from pathlib import Path
import json
import os
import sys
import tempfile

if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
    sys.exit('isolated interpreter required')
if len(sys.argv)!=1 or os.getuid()!=os.geteuid() or os.geteuid()==0:
    sys.exit('normal user and no arguments required')
source=Path(__file__).resolve().parent
sys.path.insert(0,str(source))
sys.path.insert(1,str(source/'tests'))

from retrospective_mount_core import CODE,_run_projection
from retrospective_fullsize_fixture import generate_full_size,exact_report
from retrospective_fixture_launch import _snapshot

old=os.umask(0o077)
try:
    with tempfile.TemporaryDirectory(prefix='nifty-core-generated-') as t:
        parent=Path(t)
        generate_full_size(parent)
        base=parent/'generated'
        sentinel=base/'app/data/warehouse-v1/sealed/raw/validation/sentinel'
        sentinel.parent.mkdir(parents=True,exist_ok=True)
        sentinel.write_bytes(b'generated excluded')
        before=_snapshot(base)
        cfg=json.loads((parent/'generated-config.json').read_bytes())
        code={name:(source/name).read_bytes() for name in CODE}
        report=_run_projection(base/'app',base/'references',**cfg,reference_children=2,code=code)
        exact_report(report)
        if _snapshot(base)!=before: raise ValueError('generated originals changed')
        print(json.dumps(dict(status='PASS',evidence='SHARED_CORE_GENERATED_ONLY',
            sessions=report['scheduled_sessions'],candles=report['observed_1m']+report['observed_5m'],
            source_files_unchanged=True,real_inspection_authorized=False,
            real_training_authorized=False),sort_keys=True))
finally: os.umask(old)
