"""Stage a daily proposal from locally licensed normalized inputs. Offline only."""
from datetime import date
import json
from pathlib import Path
import sys

from .controls import digest
from .provider import INDEX
from .recorder import contract_master, integer, sessions
from .store import Halt, private_directory


def proposal(template, day, calendar, published):
    rules = template['selection']
    if calendar['source'] != rules['calendar_source'] or published['source'] != rules['master_source']:
        raise Halt('unexpected daily source')
    if day != published['day'] or day not in calendar['sessions']:
        raise Halt('dated master or calendar missing')
    expiry = date.fromisoformat(day)
    selected = []
    for kind in ('FUT', 'CE', 'PE'):
        eligible = [row for row in published['contracts']
                    if row['underlying_key'] == INDEX and row['segment'] == 'NSE_FO'
                    and row['instrument_type'] == kind and date.fromisoformat(row['expiry']) >= expiry
                    and (kind == 'FUT' or rules['min_strike'] <= row['strike_price'] <= rules['max_strike'])]
        eligible.sort(key=lambda row: (row['expiry'], row.get('strike_price') or 0, row['instrument_key']))
        count = integer(rules['counts'], kind, 1, template['max_subscriptions'] - 2)
        if len(eligible) < count:
            raise Halt('daily basket incomplete')
        selected.extend(eligible[:count])
    scope = dict(template, sessions={day: calendar['sessions'][day]},
                 calendar_evidence=calendar['source'], masters={day: {
                     'source': published['source'], 'as_of': published['as_of'], 'contracts': selected,
                     'rules_sha256': digest(rules), 'source_master_sha256': digest(published),
                     'source_calendar_sha256': digest(calendar)}})
    sessions(scope)
    contract_master(scope, day)
    return scope


def main():
    if len(sys.argv) != 6:
        raise SystemExit('Usage: python -m prospective.stage TEMPLATE DAY CALENDAR MASTER PRIVATE_OUTPUT_DIR')
    template, day, calendar, master, target = sys.argv[1:]
    paths = list(map(Path, (template, calendar, master)))
    source = []
    for path in paths:
        with path.open('rb') as f:
            raw = f.read(32 * 1024**2 + 1)
        if len(raw) > 32 * 1024**2:
            raise Halt('normalized stage input too large')
        source.append(json.loads(raw))
    scope = proposal(source[0], day, source[1], source[2])
    with (private_directory(Path(target)) / (day + '.proposal.json')).open('x') as out:
        json.dump(scope, out, allow_nan=False)
    print('Proposed scope SHA-256', digest(scope))


if __name__ == '__main__':
    main()
