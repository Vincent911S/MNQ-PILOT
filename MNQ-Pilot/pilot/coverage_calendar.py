"""Coverage calendar only: never changes strategy hours or account risk days."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo
import hashlib
import json
from .domain import stamp, trading_day


@dataclass(frozen=True)
class Session:
    day: str
    verified: bool
    intervals: tuple[tuple[datetime, datetime], ...]
    reason: str = ''


class CoverageCalendar:
    def __init__(self, spec):
        self.spec = json.loads(json.dumps(spec))
        self.version = spec['version']
        self.digest = hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
        self.zone = ZoneInfo(spec['timezone'])
        self.first, self.last = date.fromisoformat(spec['valid_from']),date.fromisoformat(spec['valid_through'])
        if self.first>self.last:raise ValueError('Invalid calendar validity range')
        self.unknown = [(date.fromisoformat(a),date.fromisoformat(b)) for a,b in spec.get('unverified_ranges',[])]
        if any(a>b for a,b in self.unknown):raise ValueError('Invalid unverified calendar range')
        self._intervals(self.first,spec['regular_intervals'])
        for day,intervals in spec.get('overrides',{}).items():
            self._intervals(date.fromisoformat(day),intervals)

    def _intervals(self, day, intervals):
        def point(value):
            offset,clock=value.split()
            t=time.fromisoformat(clock)
            if t.second or t.microsecond or t.tzinfo or int(offset) not in (-1,0):
                raise ValueError('Calendar boundaries require local whole minutes and day offset -1 or 0')
            return stamp(datetime.combine(day+timedelta(days=int(offset)),t,self.zone))
        result=tuple((point(a),point(b)) for a,b in intervals)
        if any(a>=b for a,b in result) or any(b>c for (a,b),(c,d) in zip(result,result[1:])):
            raise ValueError('Calendar intervals overlap or are reversed')
        return result

    @lru_cache(maxsize=512)
    def session(self, day):
        day=date.fromisoformat(day) if isinstance(day,str) else day
        key=day.isoformat()
        if self.spec.get('unavailable'):return Session(key,False,(),'CALENDAR_CONFIG_UNAVAILABLE')
        if not self.first<=day<=self.last:return Session(key,False,(),'CALENDAR_OUT_OF_RANGE')
        if key in self.spec.get('overrides',{}):
            return Session(key,True,self._intervals(day,self.spec['overrides'][key]))
        if day.weekday()>=5:return Session(key,True,())
        if any(a<=day<=b for a,b in self.unknown):return Session(key,False,(),'HOLIDAY_SCHEDULE_UNVERIFIED')
        if self.spec.get('unverified_expiry_fridays') and day.month in (3,6,9,12) and day.weekday()==4 and 15<=day.day<=21:
            return Session(key,False,(),'CONTRACT_EXPIRY_SCHEDULE_UNVERIFIED')
        return Session(key,True,self._intervals(day,self.spec['regular_intervals']))

    def previous_session(self, day):
        day=date.fromisoformat(day) if isinstance(day,str) else day
        for offset in range(1,32):
            session=self.session(day-timedelta(days=offset))
            if not session.verified or session.intervals:return session
        return Session(day.isoformat(),False,(),'NO_PRIOR_SESSION')

    def expected(self, start, end):
        start,end=stamp(start),stamp(end)
        if end<start or end-start>timedelta(days=35):raise ValueError('Invalid coverage interval')
        expected=set();unknown=[]
        first=date.fromisoformat(trading_day(start));last=date.fromisoformat(trading_day(end-timedelta(microseconds=1)))
        day=first
        while day<=last:
            session=self.session(day)
            if not session.verified:unknown.append(session.reason+':'+session.day)
            for left,right in session.intervals:
                left=max(left,start);right=min(right,end)
                minute=int(left.timestamp()//60)
                if left.second or left.microsecond:minute+=1
                while (minute+1)*60<=right.timestamp():
                    expected.add(minute);minute+=1
            day+=timedelta(days=1)
        return expected,tuple(unknown)


@lru_cache(maxsize=1)
def default_calendar():
    path=Path(__file__).resolve().parent.parent/'calendar-coverage.json'
    try:return CoverageCalendar(json.loads(path.read_text(encoding='utf-8')))
    except (OSError,ValueError,TypeError,KeyError):
        return CoverageCalendar({'version':'unavailable-calendar','timezone':'America/New_York',
            'valid_from':'2000-01-01','valid_through':'2100-12-31','regular_intervals':[],
            'unavailable':True})
