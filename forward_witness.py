"""Replayable append-only accounting witness, independent of mutable SQL counters.

A writer can append new valid events but cannot erase earlier reservations if
the filesystem append-only and root custody assumptions hold. Settlement
truthfulness still depends on the reviewed evaluator and transport.
"""
import json
import re
from forward_budget import Blocked, BYTES, JOBS, OPERATIONS, RESERVATION

MAX_LOG = 65536


def line(event):
    return json.dumps(event,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n'


def replay(text,transition,*,bind_receipts=False):
    if len(text)>MAX_LOG or not text.endswith('\n'):
        raise Blocked('incomplete or oversized witness')
    try:
        records = [json.loads(s) for s in text.splitlines()]
        if not records or records[0]!={'transition':transition,'version':2}:
            raise Blocked('witness registration mismatch')
        rows = []
        for event in records[1:]:
            if not isinstance(event,dict):
                raise Blocked('invalid witness event')
            kind = event.get('event')
            ident = event.get('id')
            if type(ident) is not int:
                raise Blocked('invalid attempt identifier')
            if kind=='reserve':
                if set(event)!={'event','id','day','minutes'}:
                    raise Blocked('unexpected reservation fields')
                day,minutes = event['day'],event['minutes']
                if type(minutes) is not int or (day,minutes) not in JOBS:
                    raise Blocked('invalid reservation scope')
                prior = [r for r in rows if (r[1],r[2])==(day,minutes)]
                if (ident!=len(rows)+1 or len(rows)>=OPERATIONS or len(prior)>=3
                        or any(r[4] in ('pending','blocked') for r in rows)
                        or any(r[4]=='success' for r in prior)
                        or sum(r[3] for r in rows)+RESERVATION>BYTES):
                    raise Blocked('invalid or excessive reservation')
                rows.append((ident,day,minutes,RESERVATION,'pending')+((None,) if bind_receipts else ()))
            elif kind=='finish':
                if set(event)!=({'event','id','outcome','bytes','receipt_sha256'} if bind_receipts else {'event','id','outcome','bytes'}):
                    raise Blocked('unexpected settlement fields')
                outcome,size = event['outcome'],event['bytes']
                if (not rows or ident!=rows[-1][0] or rows[-1][4]!='pending'
                        or outcome not in ('success','failed','blocked')
                        or type(size) is not int or not 0<=size<=RESERVATION):
                    raise Blocked('invalid settlement')
                receipt = event.get('receipt_sha256')
                if bind_receipts and ((outcome=='success' and (not isinstance(receipt,str) or not re.fullmatch('[0-9a-f]{64}',receipt))) or (outcome!='success' and receipt is not None)):
                    raise Blocked('settlement receipt binding required')
                rows[-1] = (*rows[-1][:3],size,outcome)+((receipt,) if bind_receipts else ())
            else:
                raise Blocked('unknown witness event')
        return rows
    except (ValueError,TypeError,KeyError) as exc:
        raise Blocked('malformed witness') from exc


def transition_event(before,after,*,bind_receipts=False):
    if len(after)==len(before)+1 and after[:-1]==before and after[-1][3:]==((RESERVATION,'pending',None) if bind_receipts else (RESERVATION,'pending')):
        ident,day,minutes = after[-1][:3]
        return dict(event='reserve',id=ident,day=day,minutes=minutes)
    if (before and len(after)==len(before) and before[:-1]==after[:-1]
            and before[-1][:3]==after[-1][:3] and before[-1][4]=='pending'):
        ident,_,_,size,outcome = after[-1][:5]
        event = dict(event='finish',id=ident,bytes=size,outcome=outcome)
        if bind_receipts:
            event['receipt_sha256'] = after[-1][5]
        return event
    raise Blocked('unexpected SQL transition')
