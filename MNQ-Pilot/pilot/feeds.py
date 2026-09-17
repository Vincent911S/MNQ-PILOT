import csv,math,random
from datetime import datetime,timedelta,timezone
from .domain import Print,NY,tick_round
from .market_data import TradeEvent
from .recording import FIELDS


def recording_event(row,p):
    values=[row.get(k,'') for k in FIELDS]
    if not any(values):return None
    if not all(values):raise ValueError('Incomplete recording provenance')
    return TradeEvent(row['contract_id'],row['connection_id'],int(row['sequence']),
                      row['received_at'],p.timestamp,p.price,p.volume,p.side,
                      provider=row['provider'],schema_version=int(row['schema_version']))

def read_events(path):
    """Real trade prints only. No invented bid/ask delta from candles."""
    previous=None;identity=None;seen=False;sequences={};connection=None
    with open(path,newline='',encoding='utf-8-sig') as f:
        reader=csv.DictReader(f)
        if not {'timestamp','price','volume'}.issubset(reader.fieldnames or []):
            raise ValueError('CSV requires timestamp,price,volume; optional side is buy/sell/unknown')
        for i,row in enumerate(reader,2):
            side=str(row.get('side','unknown')).strip().lower()
            if side not in ('buy','sell','unknown','1','-1','0',''):raise ValueError(f'Invalid side at row {i}')
            p=Print(row['timestamp'],float(row['price']),int(row['volume']),1 if side in ('buy','1') else -1 if side in ('sell','-1') else 0)
            event=recording_event(row,p)
            contract=event.contract_id if event else None
            if seen and contract!=identity:raise ValueError('Mixed or unknown contract identities; split the recording before replay')
            identity=contract;seen=True
            if event:
                if event.connection_id!=connection and event.connection_id in sequences:
                    raise ValueError('Obsolete recording connection epoch reappeared')
                if event.sequence<=sequences.get(event.connection_id,0):raise ValueError('Duplicate or out-of-order recording receipt sequence')
                sequences[event.connection_id]=event.sequence
                connection=event.connection_id
            if previous and p.timestamp<previous:raise ValueError(f'CSV is not chronological at row {i}')
            previous=p.timestamp;yield event or p


def read_csv(path):
    """Compatibility reader for consumers that only need validated prints."""
    for row in read_events(path):
        yield row.to_print() if isinstance(row,TradeEvent) else row

def demo_prints():
    """Deterministic SYNTHETIC prints. Never eligible for model training."""
    rng=random.Random(5070)
    for d in range(3):
        start=datetime(2026,9,8+d,8,30,tzinfo=NY)
        for k in range(900):
            x=k/2
            if d==0:price=23200+170*math.sin(x/45)+.24*x+12*math.sin(x/3)
            elif d==1:price=23250+.43*x+13*math.sin(x/4)+3*math.sin(x/1.7)
            else:price=23480-.38*x+14*math.sin(x/4)+3*math.sin(x/1.7)
            price=tick_round(price+rng.gauss(0,.4))
            p=Print(start+timedelta(seconds=30*k),price,rng.randint(3,45),1 if rng.random()<(.65 if d==1 else .35 if d==2 else .5) else -1)
            yield p

def write_demo(path):
    with open(path,'w',newline='') as f:
        w=csv.writer(f);w.writerow(['timestamp','price','volume','side'])
        for p in demo_prints():w.writerow([p.timestamp.isoformat(),p.price,p.volume,'buy' if p.side==1 else 'sell'])
