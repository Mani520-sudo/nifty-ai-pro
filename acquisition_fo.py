"""NSE dated derivatives bhavcopy: bounded ZIP, daily contract volume and OI."""
import csv
from datetime import datetime
from decimal import Decimal
from io import BytesIO, TextIOWrapper
from zipfile import BadZipFile, ZipFile
from warehouse_store import ohlc, price
from zlib import error as CompressionError


def decode_derivatives(job, body):
    legacy = job.instrument == 'legacy'
    expected = job.url.rsplit('/',1)[1][:-4]
    required = (('INSTRUMENT','SYMBOL','EXPIRY_DT','STRIKE_PR','OPTION_TYP','CONTRACTS','OPEN_INT','TIMESTAMP')
                if legacy else ('FinInstrmTp','TckrSymb','XpryDt','StrkPric','OptnTp','TtlTradgVol','OpnIntrst','TradDt'))
    try:
        with ZipFile(BytesIO(body)) as archive:
            files = archive.infolist()
            if (len(files)!=1 or files[0].filename.lower()!=expected.lower()
                    or files[0].file_size>32*1024**2 or files[0].flag_bits & 1):
                raise ValueError('unexpected derivatives archive')
            with archive.open(files[0]) as stream, TextIOWrapper(stream,encoding='utf-8-sig',newline='') as text:
                reader = csv.DictReader(text)
                if not set(required)<=set(reader.fieldnames or ()):
                    raise ValueError('unrecognized derivatives schema')
                rows = {}
                for row in reader:
                    kind,symbol,expiry,strike,side,volume,oi,day = (row[k].strip() for k in required)
                    fmt = '%d-%b-%Y' if legacy else '%Y-%m-%d'
                    if datetime.strptime(day,fmt).date()!=job.day:
                        raise ValueError('wrong report date')
                    if symbol!='NIFTY' or kind not in (('FUTIDX','OPTIDX') if legacy else ('IDF','IDO')):
                        continue
                    expiry = datetime.strptime(expiry,fmt).date()
                    is_option = kind in ('OPTIDX','IDO')
                    if (expiry < job.day or not volume.isascii() or not volume.isdecimal()
                            or not oi.isascii() or not oi.isdecimal()
                            or (is_option and (side not in ('CE','PE') or not Decimal(strike).is_finite()
                                                or Decimal(strike)<=0))):
                        raise ValueError('invalid derivative observation')
                    key = (str(expiry),side if is_option else 'FUT',Decimal(strike) if is_option else Decimal(0))
                    if key in rows:
                        raise ValueError('duplicate dated contract')
                    rows[key] = dict(underlying=symbol,session=str(job.day),expiry=str(expiry),side=key[1],
                                     strike=str(key[2]) if is_option else None, reported_volume=int(volume),
                                     reported_oi=int(oi), volume_field=required[5], oi_field=required[6])
                    fields = (('OPEN','HIGH','LOW','CLOSE','SETTLE_PR') if legacy else
                              ('OpnPric','HghPric','LwPric','ClsPric','SttlmPric'))
                    if any(k in row for k in fields):
                        if not all(k in row for k in fields):
                            raise ValueError('partial daily price schema')
                        # Zero price fields on untraded contracts do not establish an OHLC bar.
                        prices = [Decimal(row[k]) for k in fields[:4]]
                        settlement = Decimal(row[fields[4]])
                        rows[key].update(daily_ohlc=None if not any(prices) else list(map(str,ohlc(prices))),
                                         daily_settlement=str(price(settlement)) if settlement else None,
                                         price_fields=list(fields),price_unit='INR premium per unit' if is_option else 'index points',
                                         price_frequency='daily')
    except (BadZipFile,RuntimeError,NotImplementedError,EOFError,CompressionError) as err:
        raise ValueError('invalid derivatives archive') from err
    if not rows:
        raise ValueError('no eligible contracts')
    return [rows[k] for k in sorted(rows)]
