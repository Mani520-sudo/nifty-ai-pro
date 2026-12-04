"""Bounded downloads for public series, broker metadata and NSE derivatives archives."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from acquire import NoRedirect
from pilot_budget import Stop, now
from warehouse_fetch import BodyFailure, read_body


def fetch_json(ledger, job, credential, check, opener=None, sleep=time.sleep):
    ledger.check(job)
    ledger.require_source_open(job.source)
    receipt = ledger.receipt(job)
    if receipt:
        ledger.raw(receipt)
        return 'cached'
    prior = ledger.job_outcome(job)
    if prior in ('absent','route_invalid','exhausted','oversize','slow'):
        return prior
    url = job.url
    headers = {'Accept':'application/json'}
    if job.source in ('upstox','fred'):
        if not isinstance(credential,str) or not re.fullmatch('[A-Za-z0-9._~-]+',credential):
            raise Stop('valid source-specific read credential required')
        if job.source == 'fred':
            url += '&'+urlencode({'api_key':credential})
        else:
            headers['Authorization'] = 'Bearer '+credential
    elif job.source!='nse' or job.dataset!='oi_volume' or credential is not None:
        raise Stop('unsupported JSON source')
    elif job.dataset=='oi_volume':
        headers = {'Accept':'application/zip'}
    opener = opener or build_opener(ProxyHandler({}),NoRedirect())
    while True:
        ident, limit, attempt = ledger.reserve(job,sleep,check)
        code = None
        try:
            try:
                response = opener.open(Request(url,headers=headers),timeout=20)
            except HTTPError as err:
                response = err
            with response:
                code = response.getcode()
                retry = response.headers.get('Retry-After')
                if code==400 and job.source=='fred':
                    body = read_body(response,min(8192,limit),lambda:ledger.reserve_probe_byte(ident))
                elif code != 200:
                    # No error-body read. A key can appear in an error URL or message.
                    body = b''
                else:
                    body = read_body(response,limit,lambda:ledger.reserve_probe_byte(ident))
        except BodyFailure as err:
            ledger.finish(ident,'invalid' if code==400 else err.state,code,err.size)
            raise
        except (OSError,URLError,HTTPException):
            # Retain the pessimistic charge on uncertain reads.
            raise Stop('JSON transport interrupted') from None
        if code in (429,500,502,503,504):
            delay = 2**attempt
            try:
                if retry:
                    seconds = (int(retry) if retry.isascii() and retry.isdecimal()
                               else (parsedate_to_datetime(retry)-datetime.now(timezone.utc)).total_seconds())
                    delay = max(delay, seconds)
                    if delay > 86400:
                        raise ValueError
            except (ValueError,TypeError,OverflowError):
                ledger.finish(ident,'invalid',code,0)
                raise Stop('invalid retry window') from None
            state = 'retry' if attempt<3 else 'exhausted'
            ledger.finish(ident,state,code,0,time.time()+delay)
            if state=='exhausted':
                return state
            continue
        if code==401:
            ledger.finish(ident,'credential',code,0)
            raise Stop('HTTP 401; check credentials before resuming')
        if code==400 and job.source=='fred':
            try:
                message = json.loads(body)
                missing = (message.get('error_code')==400 and message.get('error_message') in (
                    'Bad Request.  The series does not exist.', 'Bad Request. The series does not exist.'))
            except (ValueError, AttributeError, RecursionError):
                missing = False
            if missing:
                ledger.finish(ident,'route_invalid',code,len(body))
                return 'route_invalid'
        if code == 404:
            ledger.finish(ident,'absent',code,0)
            return 'absent'
        if code != 200 or not body or (credential and credential.encode() in body):
            ledger.finish(ident,'denied' if code in (402,403) or 300<=code<400 else 'invalid',code,len(body))
            raise Stop('source access or payload rejected')
        try:
            envelope = None if job.dataset=='oi_volume' else json.loads(body)
            valid = (body.startswith(b'PK\x03\x04') if job.dataset=='oi_volume' else
                     isinstance(envelope,dict) and (isinstance(envelope.get('release_dates' if job.dataset=='event_calendar' else 'observations'),list)
                     if job.source=='fred' else envelope.get('status')=='success' and isinstance(envelope.get('data'),list)))
        except (ValueError,RecursionError):
            valid = False
        if not valid:
            ledger.finish(ident,'invalid',code,len(body))
            raise Stop('unexpected provider envelope')
        ledger.store(job,body,now())
        ledger.finish(ident,'stored',code,len(body))
        return 'stored'
