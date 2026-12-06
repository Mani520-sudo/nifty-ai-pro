"""Offline NIFTY directional research only; no order placement or live signals."""
import argparse, json
from uuid import uuid4
from hashlib import sha256
from quality import expected, prices
from pathlib import Path
from datetime import date
import numpy as np
import pandas as pd
from warehouse_plan import IST, calendar_day
from warehouse_research import check_rows, close_grid
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, balanced_accuracy_score, log_loss, brier_score_loss

FEATURES = ['r1','r3','r6','range','body','ema_gap','volatility','minute']

def warehouse_input(frame):
    markers = {'split', 'quality_status', 'snapshot_sha256', 'bar_open_utc',
               'bar_end_utc', 'rights_id', 'received_utc', 'inputs_received_utc',
               'raw_sha256', 'raw_volume', 'raw_oi'}
    return bool(markers.intersection(frame.columns) or frame.attrs.get('warehouse'))


def check_calendar(frame, calendar, start, end, minutes):
    if not start or not end:
        raise ValueError('supply independent calendar coverage bounds')
    start, end = (date.fromisoformat(str(bound)) for bound in (start, end))
    for bound in (start, end):
        calendar_day(bound)
    supplied, _ = expected(calendar, start, end, minutes)
    open_rows = calendar.loc[calendar.status.eq('open')]
    by_date = open_rows.groupby(open_rows.date.astype(str))
    for day in pd.date_range(start, end).date:
        windows = calendar_day(day)['windows']
        rows = by_date.indices.get(day.isoformat(), [])
        observed = sorted((pd.Timestamp(f'{day} {row.open}'), pd.Timestamp(f'{day} {row.close}'))
                          for row in open_rows.iloc[rows].itertuples())
        registered = [(pd.Timestamp(f'{day} {opening}'), pd.Timestamp(f'{day} {closing}'))
                      for opening, closing in windows]
        if observed != registered:
            raise ValueError(f'exchange schedule mismatch: supplied calendar differs from registered windows on {day}')
    if not pd.DatetimeIndex(frame.timestamp).equals(supplied.tz_convert(IST)):
        raise ValueError('exchange schedule mismatch: candles differ from the registered grid')


def open_windows(day):
    windows = calendar_day(day)['windows']
    if not windows:
        raise ValueError(f'exchange schedule mismatch: registered closure on {day}')
    return windows


def check_legacy_closes(frame, minutes, *, full_grid):
    if type(minutes) is not int or minutes not in (1, 5):
        raise ValueError('unsupported interval')
    if not isinstance(frame.timestamp.dtype, pd.DatetimeTZDtype):
        raise ValueError('legacy close timestamps require an explicit timezone')
    local = frame.timestamp.dt.tz_convert(IST)
    if not frame.session.astype(str).eq(local.dt.date.astype(str)).all():
        raise ValueError('legacy session disagrees with local close')
    if local.hasnans or local.duplicated().any() or not local.is_monotonic_increasing:
        raise ValueError('invalid legacy close sequence')
    for day, rows in local.groupby(local.dt.date, sort=False):
        actual = pd.DatetimeIndex(rows)
        grid = close_grid(day, open_windows(day), minutes)
        if not (actual.equals(grid) if full_grid else actual.isin(grid).all()):
            raise ValueError(f'candles differ from the registered close grid on {day}')


def load(path, calendar=None, start=None, end=None, minutes=5, *, allow_unverified=False):
    d = pd.read_csv(path, dtype={'snapshot_sha256': str})
    required = {'timestamp','open','high','low','close'}
    if not required.issubset(d): raise ValueError(f'Missing columns: {required-set(d)}')
    t = pd.to_datetime(d.timestamp, errors='raise')
    if t.empty and calendar is not None:
        t = t.dt.tz_localize(IST)
    if not isinstance(t.dtype, pd.DatetimeTZDtype):
        raise ValueError('Timestamps must have explicit timezone (e.g. +05:30)')
    d['timestamp'] = t.dt.tz_convert(IST)
    if d.timestamp.duplicated().any() or not d.timestamp.is_monotonic_increasing: raise ValueError('Duplicate or unordered candles')
    d[['open','high','low','close']] = prices(d)
    warehouse = warehouse_input(d)
    if warehouse:
        check_rows(d, minutes, allow_unverified, full_grid=True)
        d.attrs.update(warehouse=True, allow_unverified=allow_unverified)
    sessions = d.timestamp.dt.date
    if not warehouse and 'session' in d and not d.session.eq(sessions.astype(str)).all():
        raise ValueError('legacy session disagrees with local close')
    d['session'] = sessions
    if calendar is not None:
        if not warehouse:
            for day in sessions.unique():
                open_windows(day)
        check_calendar(d, calendar, start, end, minutes)
    elif not warehouse:
        check_legacy_closes(d, minutes, full_grid=True)
    d.attrs['minutes'] = minutes
    return d

def features(d, horizon=2, opening=False):
    minutes = d.attrs.get("minutes", 5)
    if warehouse_input(d):
        check_rows(d, minutes, d.attrs.get('allow_unverified', False), full_grid=True)
    else:
        check_legacy_closes(d, minutes, full_grid=False)
    selected = ["range","body","minute"] if opening else FEATURES
    if horizon*minutes not in [1,5,10,15,30]: raise ValueError('Unsupported horizon')
    out=[]
    # Reset bar-count lookbacks at every discontinuity as well as session boundary.
    # Partial legacy frames and registered intraday breaks must not compress time.
    segment = d.timestamp.diff().ne(pd.Timedelta(minutes=minutes)).cumsum()
    for _,g in d.groupby(['session', segment],sort=False):
        g=g.copy()
        g['timestamp'] = g.timestamp.dt.tz_convert(IST)
        c=g.close; r=c.pct_change()
        for n in [1,3,6]: g[f'r{n}']=c.pct_change(n)
        g['range']=(g.high-g.low)/c; g['body']=(c-g.open)/g.open
        g['ema_gap']=c/c.ewm(span=12,adjust=False,min_periods=6).mean()-1
        g['volatility']=r.rolling(6).std(); g['minute']=g.timestamp.dt.hour*60+g.timestamp.dt.minute-555
        g['future_return']=(c.shift(-horizon)/c-1).where(
            g.timestamp.shift(-horizon)-g.timestamp == np.timedelta64(horizon*minutes,'m'))
        g=g.dropna(subset=selected+['future_return'])
        g=g[(g.minute>=0)&(g.minute+horizon*minutes<=75)]
        g=g.copy(); g['movement']=np.sign(g.future_return).astype(int); g['target']=(g.future_return>0).astype(int)
        out.append(g)
    result = pd.concat(out,ignore_index=True)
    result.attrs.update(d.attrs)
    return result

def splits(d):
    from pilot_sessions import DEVELOPMENT_DATES
    if warehouse_input(d):
        check_rows(d, d.attrs.get('minutes'), d.attrs.get('allow_unverified', False), full_grid=False)
        return (d[d.split.eq('development')].copy(), d[d.split.eq('validation')].copy(),
                d.iloc[:0].copy())
    labels = d.session.astype(str)
    days = sorted(labels.unique())
    dates = [date.fromisoformat(day) for day in days]
    if any(day != parsed.isoformat() for day, parsed in zip(days, dates)):
        raise ValueError('legacy sessions require ISO calendar dates')
    if 'timestamp' in d:
        if (not isinstance(d.timestamp.dtype, pd.DatetimeTZDtype)
                or not labels.eq(d.timestamp.dt.tz_convert(IST).dt.date.astype(str)).all()):
            raise ValueError('legacy session disagrees with local close')
    open_day = [bool(calendar_day(day)['windows']) for day in dates]
    n = len(days)
    if sum(open_day) < 60:
        raise ValueError('Need at least 60 eligible sessions; far more recommended for real research')
    a, b = int(n*.6), int(n*.8)
    # Move gaps outward only, preserving the original training and holdout
    # limits when a nominal gap or its neighbor falls on a closed date.
    left = next((i for i in range(a-1, 0, -1) if all(open_day[i-1:i+2])), None)
    right = next((i for i in range(b-1, n-1) if all(open_day[i-1:i+2])), None)
    if left is None or right is None:
        raise ValueError('cannot establish a legacy session embargo')
    eligible = {day for day, is_open in zip(days, open_day) if is_open}
    if 'timestamp' in d:
        check_legacy_closes(d[labels.isin(eligible)], d.attrs.get('minutes', 5), full_grid=False)
    heldout = [day for day, day_date in zip(days[right+1:], dates[right+1:])
               if day in eligible and day_date not in DEVELOPMENT_DATES]
    if not heldout:
        raise ValueError('no eligible held-out sessions after development exclusions')
    return tuple(d[labels.isin(eligible.intersection(s))].copy()
                 for s in (days[:left], days[left+1:right], heldout))

def model_list(extended=False):
    m={'logistic':make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000)), 'hist_gradient':HistGradientBoostingClassifier(max_iter=150,random_state=42)}
    if extended:
        from xgboost import XGBClassifier
        from lightgbm import LGBMClassifier
        m.update(xgboost=XGBClassifier(n_estimators=300,max_depth=4,learning_rate=.04,random_state=42,n_jobs=-1),lightgbm=LGBMClassifier(n_estimators=300,learning_rate=.04,random_state=42,n_jobs=-1,verbosity=-1))
    return m

def scores(y,p):
    pred=(p>=.5).astype(int)
    return { 'n':len(y),'accuracy':float(accuracy_score(y,pred)), 'balanced_accuracy':float(balanced_accuracy_score(y,pred)) if y.nunique()>1 else None, 'brier':float(brier_score_loss(y,p,pos_label=1)), 'log_loss':float(log_loss(y,p,labels=[0,1])) }

def run(d,horizon=2,extended=False,opening=False):
    selected = ["range","body","minute"] if opening else FEATURES
    train,val,test=splits(features(d,horizon,opening)); result={}; forecasts=[]
    if warehouse_input(d):
        # Phase 2C prepares the fixed partitions only. Evaluation has separate custody.
        info = dict(status='warehouse_partitions_prepared', warehouse_snapshot=d.snapshot_sha256.iloc[0],
                    horizon_minutes=horizon*d.attrs['minutes'], features=selected,
                    splits={name:dict(sessions=part.session.nunique(), rows=len(part))
                            for name,part in [('development',train), ('validation',val)]},
                    quality_counts_by_session=d.groupby('quality_status').session.nunique().to_dict())
        return info,pd.DataFrame()
    if train.target.nunique() != 2:
        raise ValueError('training requires up and non-up examples')
    base=float(train.target.mean())
    # Empirical up frequency for each previous-return sign, fitted on training only.
    rates = train.groupby(np.sign(train.r1)).target.mean()
    def momentum(frame):
        return np.sign(frame.r1).map(rates).fillna(base).to_numpy()
    models=model_list(extended)
    for name,model in {'constant':None,'momentum':None,**models}.items():
        if model is not None: model.fit(train[selected],train.target)
        def predict(f):
            if name=='constant': return np.full(len(f),base)
            if name=='momentum': return momentum(f)
            return model.predict_proba(f[selected])[:,1]
        result[name]={'validation':scores(val.target,predict(val))}
        # Select using validation only; the held-out set is reported for the locked winner and baselines.
    winner=min(result,key=lambda k:result[k]['validation']['log_loss'])
    for name in dict.fromkeys(['constant','momentum',winner]):
        if name=='constant': p=np.full(len(test),base)
        elif name=='momentum': p=momentum(test)
        else: p=models[name].predict_proba(test[selected])[:,1]
        result[name]['heldout']=scores(test.target,p)
        forecasts.append(pd.DataFrame({'timestamp':test.timestamp,'model':name,'p_up_raw':p,'actual_up':test.target,'actual_movement':test.movement}))
    info={'warning':'Direction only; NOT options P&L, calibrated signal, or live recommendation.', 'horizon_minutes':horizon*d.attrs.get('minutes',5),'features':selected,'target':'up versus flat or down','selected_by_validation_log_loss':winner,'splits':{k:{'sessions':int(f.session.nunique()),'first':str(f.session.min()),'last':str(f.session.max())} for k,f in [('train',train),('validation',val),('heldout',test)]},'models':result}
    return info,pd.concat(forecasts,ignore_index=True)

def main():
    p = argparse.ArgumentParser()
    p.add_argument('csv', type=Path)
    p.add_argument('--minutes', type=int, choices=[1,5], default=5)
    p.add_argument('--horizon', type=int, help='horizon in input bars')
    p.add_argument('--opening', action='store_true', help='separate first-bar feature benchmark')
    p.add_argument('--calendar', type=Path)
    p.add_argument('--start')
    p.add_argument('--end')
    p.add_argument('--allow-unverified', action='store_true', help='allow explicitly marked warehouse rows missing a daily reference')
    p.add_argument('--extended', action='store_true')
    p.add_argument('--out', type=Path, default=Path('reports'))
    args = p.parse_args()
    if args.horizon is None:
        args.horizon = 10 // args.minutes
    folder = args.out / uuid4().hex
    folder.mkdir(parents=True)
    metadata = dict(id=folder.name, input_sha256=sha256(args.csv.read_bytes()).hexdigest(),
                    parameters={k:str(v) for k,v in vars(args).items()}, status='started')
    metadata['code_and_lock'] = {name:sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                 for name in ('research.py','quality.py','pilot_sessions.py','requirements.lock')}
    manifest = folder/'run.json'
    try:
        calendar = pd.read_csv(args.calendar) if args.calendar else None
        if args.calendar:
            metadata['calendar_sha256'] = sha256(args.calendar.read_bytes()).hexdigest()
        elif args.start or args.end:
            raise ValueError('date bounds require --calendar')
        data = load(args.csv, calendar, args.start, args.end, args.minutes, allow_unverified=args.allow_unverified)
        if warehouse_input(data):
            for name in ('warehouse_plan.py','warehouse_research.py','requirements-warehouse.lock'):
                metadata['code_and_lock'][name] = sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
        info,preds = run(data,args.horizon,args.extended,args.opening)
        (folder/'direction_report.json').write_text(json.dumps(info,indent=2))
        if not preds.empty:
            preds.to_csv(folder/'heldout_predictions.csv',index=False)
        metadata['status'] = 'complete'
        print(json.dumps(info,indent=2))
    except Exception as error:
        metadata.update(status='failed', error=type(error).__name__)
        raise
    finally:
        manifest.write_text(json.dumps(metadata,indent=2))

if __name__=='__main__': main()
