"""Read-only inventory for the v1.2 deployment review; no prices or secrets.

Reports only known path status, candidate service names and process IDs.
It does not establish retirement, authorization, or independent custody.
"""
import json
import os
from pathlib import Path
import re
import subprocess

MARKERS = ('nifty-ai','nifty-acquisition','nifty-evaluator','warehouse.py',
           'warehouse_fetch.py','acquisition.py','coverage_pilot.py',
           'intraday_pilot.py','acquire.py','prospective_recorder',
           'forward_runner.py')


def matches(value):
    return any(marker in value.lower() for marker in MARKERS)


def path_status(path):
    try:
        info = path.lstat()
        return dict(status='present',uid=info.st_uid,mode=oct(info.st_mode & 0o777),
                    symlink=path.is_symlink())
    except FileNotFoundError:
        return dict(status='not-found')
    except PermissionError:
        return dict(status='permission-denied')
    except OSError:
        return dict(status='unverified')


def process_inventory():
    found = []
    unreadable = 0
    for path in Path('/proc').iterdir():
        if not path.name.isdecimal() or int(path.name) == os.getpid():
            continue
        try:
            # Inspect only local process arguments for known markers.
            # Never return arguments, environment, URLs or credentials.
            with (path/'cmdline').open('rb') as stream:
                args = stream.read(65536).decode(errors='replace').split('\0')
        except FileNotFoundError:
            continue
        except (PermissionError,OSError):
            unreadable += 1
            continue
        if any(matches(arg) for arg in args):
            found.append(int(path.name))
    return dict(candidate_pids=sorted(found),unreadable_processes=unreadable)


def service_inventory(user):
    prefix = ['systemctl']+(['--user'] if user else [])
    found = set()
    errors = []
    for args in (['list-units','--all','--plain','--no-legend','--no-pager'],
                 ['list-unit-files','--no-legend','--no-pager']):
        try:
            p = subprocess.run(prefix+args,capture_output=True,text=True,timeout=10)
            if p.returncode != 0:
                errors.append('query failed')
                continue
            for line in p.stdout.splitlines():
                fields = line.split()
                if fields and re.fullmatch(r'[A-Za-z0-9_.@:-]+',fields[0]) and matches(fields[0]):
                    found.add(fields[0])
        except (OSError,subprocess.TimeoutExpired):
            errors.append('query unavailable')
    return dict(candidate_units=sorted(found),errors=errors)


def inventory(home):
    account = home/'.local/state/nifty-acquisition'
    warehouse = Path('/var/lib/nifty-evaluator/warehouse-app/data/warehouse-v1')
    paths = {
        'legacy_project':home/'nifty-ai-pro',
        'legacy_worker_checkout':home/'.local/share/nifty-ai-orchestrator/duo/work',
        'legacy_account':account,
        'legacy_account_db':account/'usage.sqlite',
        'legacy_account_anchor':account.with_name('.'+account.name+'.registration-id'),
        'protected_warehouse':warehouse,
        'protected_request_db':warehouse/'sealed/requests.sqlite',
        'phase2c_ledger':home/'nifty-ai-pro/data/phase2c/ledger.json',
        'vix_pilot':home/'.local/share/nifty-acquisition/vix-pilot',
        'derivatives_pilot':home/'.local/share/nifty-acquisition/derivatives-pilot',
    }
    return dict(status='BLOCKED_PENDING_CUSTODIAN_REVIEW',
                effective_additional_operations=0,
                paths={name:path_status(path) for name,path in paths.items()},
                processes=process_inventory(),
                user_units=service_inventory(True),
                system_units=service_inventory(False),
                limits=['known paths and marker matching only; not exhaustive',
                        'no provider requests, no credential or price reads',
                        'no service changes or authorization issued',
                        'custodian must verify protected originals, retire every old dispatch path, and establish independent witness custody'])


if __name__ == '__main__':
    print(json.dumps(inventory(Path.home()),indent=2))
