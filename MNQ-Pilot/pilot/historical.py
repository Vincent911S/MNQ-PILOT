"""Validated MNQ datasets. OHLC bars never become invented trade ticks."""
import csv,hashlib,json,math
from pathlib import Path
from datetime import datetime,timedelta,timezone
from .domain import stamp,TICK
from .market import Bar
from .feeds import read_csv

MAX_ROWS=2_000_000

class EmptyDatasetError(ValueError):
    """No completed bars were returned; distinct from malformed market data."""

def validated_bars(rows):
    """Shared OHLCV validation for CSV and versioned replay contexts."""
    previous=None
    for i,row in enumerate(rows,2):
        ts=stamp(row['timestamp'])
        if ts.second or ts.microsecond:raise ValueError(f'Bar {i}: timestamps must be one-minute bar OPEN times')
        if previous and ts<=previous:raise ValueError(f'Bar {i}: duplicate or out-of-order timestamp')
        values=[float(row[k]) for k in ('open','high','low','close')]
        if any(not math.isfinite(x) or x<=0 or abs(x/TICK-round(x/TICK))>1e-6 for x in values):
            raise ValueError(f'Bar {i}: prices must be positive finite MNQ tick prices')
        o,h,l,c=values;v=int(row['volume'])
        if v<0 or l>min(o,c) or h<max(o,c) or h<l:raise ValueError(f'Bar {i}: invalid OHLC/volume')
        previous=ts;yield Bar(ts.isoformat(),o,h,l,c,v)


def read_bars(path):
    with open(path,newline='',encoding='utf-8-sig') as f:
        reader=csv.DictReader(f)
        if not {'timestamp','open','high','low','close','volume'}<=set(reader.fieldnames or []):
            raise ValueError('Bar CSV needs timestamp,open,high,low,close,volume')
        yield from validated_bars(reader)

def inspect_dataset(path,kind):
    count=0;first=last=None;gaps=0;largest=0
    for row in (read_csv(path) if kind=='ticks' else read_bars(path)):
        ts=stamp(row.timestamp)
        if last:
            delta=(ts-last).total_seconds();largest=max(largest,delta)
            gaps+=delta>(60 if kind=='bars' else 10)
        if first is None:first=ts
        last=ts;count+=1
        if count>MAX_ROWS:raise ValueError('Dataset exceeds 2 million rows; split the date range')
    if not count:raise EmptyDatasetError('Dataset contains no rows')
    digest=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
    provenance={}
    if kind=='ticks':
        # read_csv above has validated that every row has the same known/unknown identity.
        with open(path,newline='',encoding='utf-8-sig') as source:
            row=next(csv.DictReader(source))
        contract=row.get('contract_id') or None
        provenance={'contract_id':contract,'provenance_status':'recorded' if contract else 'unknown',
                    'provenance_schema_version':int(row['schema_version']) if contract else None}
    return {**provenance,'kind':kind,'rows':count,'start':first.isoformat(),'end':last.isoformat(),
            'observed_gaps':gaps,'largest_gap_seconds':largest,'sha256':digest.hexdigest(),
            'instrument':'MNQ','timestamp_convention':'bar open' if kind=='bars' else 'trade timestamp'}

def download_bars(client,contract,start,end,path,cancel,progress):
    start,end=stamp(start),stamp(end)
    now=datetime.now(timezone.utc).replace(second=0,microsecond=0)
    if start>=end or end>now or end-start>timedelta(days=90):
        raise ValueError('Choose a past date range of up to 90 days')
    if start.second or end.second or start.microsecond or end.microsecond:raise ValueError('Use whole-minute boundaries')
    cursor=start;count=0;last=None
    with open(path,'w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(['timestamp','open','high','low','close','volume'])
        # One day/window cannot reach the documented 20,000-bar response cap.
        # This also handles empty weekend windows without prematurely stopping.
        while cursor<end:
            if cancel.is_set():raise InterruptedError('Cancelled')
            stop=min(end,cursor+timedelta(days=1))
            result=client.call('History/retrieveBars',{'contractId':contract['id'],'live':False,
                'startTime':cursor.isoformat(),'endTime':stop.isoformat(),'unit':2,'unitNumber':1,
                'limit':20000,'includePartialBar':False})
            bars=result.get('bars')
            if not isinstance(bars,list):raise ValueError('Historical response contains no bar list')
            if len(bars)>=20000:raise ValueError('Historical response reached its cap; range may be truncated')
            unique={}
            for b in bars:
                ts=stamp(b['t'])
                if not cursor<=ts<stop:continue
                if ts in unique and unique[ts]!=b:raise ValueError('Conflicting duplicate historical bars')
                unique[ts]=b
            for ts,b in sorted(unique.items()):
                if last and ts<=last:continue
                w.writerow([ts.isoformat(),b['o'],b['h'],b['l'],b['c'],b['v']]);last=ts;count+=1
            cursor=stop;progress((cursor-start)/(end-start),f'Downloaded {count:,} one-minute bars')
            # <=~43 requests/30 seconds, below 50/30 historical endpoint limit.
            if cursor<end and cancel.wait(.7):raise InterruptedError('Cancelled')
    return inspect_dataset(path,'bars')


def download_tail(client,contract,start,end,path,cancel,progress):
    """Allow bounded publication lag at a fixed, completed one-minute seam.

    Every retry uses the same budgeted client and strict bar validation. Never
    retry malformed data, move the seam, accept a partial bar, or invent a bar.
    """
    if stamp(end)-stamp(start)!=timedelta(minutes=1):
        raise ValueError('History tail must cover exactly one minute')
    for attempt in range(5):
        if cancel.is_set():raise InterruptedError('Cancelled')
        try:
            return download_bars(client,contract,start,end,path,cancel,progress)
        except EmptyDatasetError:
            if attempt==4:raise
            progress(0,'Waiting for completed historical bar publication')
            if cancel.wait(2):raise InterruptedError('Cancelled')
