"""Coverage calendar only: never changes strategy hours or account risk days."""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import hashlib
import json
from .domain import stamp, trading_day

MAX_POLICY_BYTES = 128 * 1024
EVIDENCE_CLAIMS = frozenset({'regular_intervals','holiday_affected_ranges','contract_expiry_rule',
                             'override_closure','override_intervals'})

@dataclass(frozen=True)
class Session:
    day: str
    verified: bool
    intervals: tuple[tuple[datetime, datetime], ...]
    reason: str = ''

class CoverageCalendar:
    def __init__(self,spec,require_evidence=False):
        if not isinstance(spec,Mapping) or not all(isinstance(k,str) for k in spec):
            raise ValueError('Calendar policy must be an object with string keys')
        try:self.spec=json.loads(json.dumps(spec,allow_nan=False))
        except (TypeError,ValueError,OverflowError,RecursionError) as error:raise ValueError('Calendar policy is not JSON-safe') from error
        spec=self.spec
        self.version=self._string(spec.get('version'),'version')
        timezone_name=self._string(spec.get('timezone'),'timezone')
        try:self.zone=ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError,ValueError,TypeError) as error:raise ValueError('Invalid calendar timezone') from error
        self.first=self._day(spec.get('valid_from'),'valid_from');self.last=self._day(spec.get('valid_through'),'valid_through')
        if self.first>self.last:raise ValueError('Invalid calendar validity range')
        self.unavailable=spec.get('unavailable',False)
        if not isinstance(self.unavailable,bool):raise ValueError('Calendar unavailable must be boolean')
        self.regular=self._interval_spec(spec.get('regular_intervals'),'regular_intervals',self.first)
        unknown=spec.get('unverified_ranges',[])
        if not isinstance(unknown,list):raise ValueError('Calendar unverified_ranges must be a list')
        self.unknown=[]
        for index,value in enumerate(unknown):
            if not isinstance(value,list) or len(value)!=2:raise ValueError('Invalid unverified calendar range')
            a=self._day(value[0],f'unverified_ranges[{index}]');b=self._day(value[1],f'unverified_ranges[{index}]')
            if a>b:raise ValueError('Invalid unverified calendar range')
            self.unknown.append((a,b))
        expiry=spec.get('unverified_expiry_fridays',False)
        if not isinstance(expiry,bool):raise ValueError('unverified_expiry_fridays must be boolean')
        self.unverified_expiry_fridays=expiry
        overrides=spec.get('overrides',{})
        if not isinstance(overrides,Mapping):raise ValueError('Calendar overrides must be an object')
        self.overrides={}
        for value,intervals in overrides.items():
            day=self._day(value,'override date')
            if not self.first<=day<=self.last:raise ValueError('Calendar override is outside validity range')
            self.overrides[value]=self._interval_spec(intervals,f'override {value}',day)
        marker=spec.get('evidence_policy')
        self.evidence_required=require_evidence or 'evidence_policy' in spec
        if self.evidence_required:self._validate_evidence(timezone_name)
        self.digest=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()

    @staticmethod
    def _string(value,name):
        if not isinstance(value,str) or not value.strip():raise ValueError(f'Calendar {name} must be a nonempty string')
        return value

    @staticmethod
    def _day(value,name):
        if not isinstance(value,str):raise ValueError(f'Calendar {name} must be an ISO date')
        try:result=date.fromisoformat(value)
        except ValueError as error:raise ValueError(f'Calendar {name} must be an ISO date') from error
        if result.isoformat()!=value:raise ValueError(f'Calendar {name} must use YYYY-MM-DD')
        return result

    def _interval_spec(self,intervals,name,day):
        if not isinstance(intervals,list):raise ValueError(f'Calendar {name} must be a list')
        result=[]
        for value in intervals:
            if not isinstance(value,list) or len(value)!=2 or not all(isinstance(v,str) for v in value):
                raise ValueError(f'Invalid calendar interval in {name}')
            result.append(tuple(value))
        self._intervals(day,result)
        return tuple(result)

    @staticmethod
    def _point_spec(value):
        parts=value.split()
        if len(parts)!=2:raise ValueError('Invalid calendar boundary')
        try:offset=int(parts[0]);clock=time.fromisoformat(parts[1])
        except ValueError as error:raise ValueError('Invalid calendar boundary') from error
        if clock.second or clock.microsecond or clock.tzinfo or offset not in (-1,0):
            raise ValueError('Calendar boundaries require local whole minutes and day offset -1 or 0')
        return offset,clock

    def _intervals(self,day,intervals):
        def point(value):
            offset,clock=self._point_spec(value)
            naive=datetime.combine(day+timedelta(days=offset),clock)
            local=naive.replace(tzinfo=self.zone,fold=0)
            other=naive.replace(tzinfo=self.zone,fold=1)
            if local.utcoffset()!=other.utcoffset() or local.astimezone(timezone.utc).astimezone(self.zone).replace(tzinfo=None)!=naive:
                raise ValueError('Calendar boundary is ambiguous or nonexistent in its timezone')
            return stamp(local)
        result=tuple((point(a),point(b)) for a,b in intervals)
        if any(a>=b for a,b in result) or any(b>c for (a,b),(c,d) in zip(result,result[1:])):
            raise ValueError('Calendar intervals overlap or are reversed')
        return result

    def _evidence_record(self,value,name,claim,exact_key,exact_value,sources):
        if not isinstance(value,Mapping):raise ValueError(f'Missing {name}')
        if set(value)!={'claim',exact_key,'applicable_from','applicable_through','source_ids'}:
            raise ValueError(f'Invalid {name} fields')
        if value.get('claim')!=claim:raise ValueError(f'Invalid {name} claim')
        if value.get(exact_key)!=exact_value:raise ValueError(f'{name} does not bind the declared value')
        first=self._day(value.get('applicable_from'),f'{name} applicable_from')
        last=self._day(value.get('applicable_through'),f'{name} applicable_through')
        if first>last:raise ValueError(f'Invalid {name} applicability')
        refs=value.get('source_ids')
        if not isinstance(refs,list) or not refs or not all(isinstance(ref,str) for ref in refs):
            raise ValueError(f'Invalid {name} source references')
        for ref in refs:
            if ref not in sources:raise ValueError(f'Unknown source reference in {name}')
            if claim not in sources[ref]:raise ValueError(f'Source does not support {name} claim')
        return first,last

    def _validate_evidence(self,timezone_name):
        policy=self.spec.get('evidence_policy')
        if (not isinstance(policy,Mapping) or set(policy)!={'schema_version','required'}
                or type(policy.get('schema_version')) is not int or policy['schema_version']!=1
                or policy.get('required') is not True):
            raise ValueError('Required calendar evidence policy is missing')
        if timezone_name!='America/New_York':raise ValueError('Evidence-required calendar must use America/New_York')
        if any(a<self.first or b>self.last for a,b in self.unknown):
            raise ValueError('Holiday-affected range is outside calendar validity')
        if any(b>=c for (a,b),(c,d) in zip(self.unknown,self.unknown[1:])):
            raise ValueError('Holiday-affected ranges overlap or are not ordered')
        source_records=self.spec.get('sources')
        if not isinstance(source_records,list) or not source_records:raise ValueError('Calendar sources must be a nonempty list')
        sources={}
        for source in source_records:
            if not isinstance(source,Mapping):raise ValueError('Invalid calendar source record')
            if set(source)!={'id','official_url','reviewed_on','claim_scope'}:raise ValueError('Invalid calendar source fields')
            source_id=self._string(source.get('id'),'source id')
            if source_id in sources:raise ValueError('Duplicate calendar source id')
            parsed=urlsplit(self._string(source.get('official_url'),'source official_url'))
            if (parsed.scheme!='https' or parsed.netloc not in ('cmegroup.com','www.cmegroup.com')
                    or parsed.username or parsed.password or parsed.query or parsed.fragment):
                raise ValueError('Calendar source must be an official CME HTTPS URL without credentials')
            self._day(source.get('reviewed_on'),'source reviewed_on')
            claims=source.get('claim_scope')
            if not isinstance(claims,list) or not claims or not all(isinstance(v,str) for v in claims):
                raise ValueError('Invalid calendar source claim scope')
            if len(set(claims))!=len(claims) or not set(claims)<=EVIDENCE_CLAIMS:
                raise ValueError('Unknown or duplicate calendar source claim')
            sources[source_id]=frozenset(claims)
        first,last=self._evidence_record(self.spec.get('regular_evidence'),'regular_evidence','regular_intervals',
            'intervals',[list(v) for v in self.regular],sources)
        if first>self.first or last<self.last:raise ValueError('Regular evidence does not cover calendar validity')
        first,last=self._evidence_record(self.spec.get('holiday_ranges_evidence'),'holiday_ranges_evidence',
            'holiday_affected_ranges','ranges',[[a.isoformat(),b.isoformat()] for a,b in self.unknown],sources)
        if first>self.first or last<self.last:raise ValueError('Holiday evidence does not cover calendar validity')
        first,last=self._evidence_record(self.spec.get('expiry_evidence'),'expiry_evidence','contract_expiry_rule',
            'rule','quarterly_third_friday',sources)
        if self.unverified_expiry_fridays is not True:raise ValueError('Expiry evidence requires conservative expiry blocking')
        if first>self.first or last<self.last:raise ValueError('Expiry evidence does not cover calendar validity')
        evidence=self.spec.get('override_evidence')
        if not isinstance(evidence,Mapping) or set(evidence)!=set(self.overrides):
            raise ValueError('Override evidence must match calendar overrides')
        for day,intervals in self.overrides.items():
            exact=[list(v) for v in intervals];claim='override_closure' if not exact else 'override_intervals'
            first,last=self._evidence_record(evidence[day],f'override_evidence[{day}]',claim,'intervals',exact,sources)
            target=date.fromisoformat(day)
            if not first<=target<=last:raise ValueError('Override evidence does not apply to override date')
        lower=(-1,time(18));upper=(0,time(18))
        for intervals in (self.regular,*self.overrides.values()):
            for pair in intervals:
                if any(not lower<=self._point_spec(value)<=upper for value in pair):
                    raise ValueError('Evidence-required intervals must stay within the 18:00 analytical day')

    @lru_cache(maxsize=512)
    def session(self,day):
        day=date.fromisoformat(day) if isinstance(day,str) else day
        if not isinstance(day,date):raise ValueError('Calendar session day must be a date')
        key=day.isoformat()
        if self.unavailable:return Session(key,False,(),'CALENDAR_CONFIG_UNAVAILABLE')
        if not self.first<=day<=self.last:return Session(key,False,(),'CALENDAR_OUT_OF_RANGE')
        if (self.evidence_required and self.unverified_expiry_fridays and day.month in (3,6,9,12)
                and day.weekday()==4 and 15<=day.day<=21):
            return Session(key,False,(),'CONTRACT_EXPIRY_SCHEDULE_UNVERIFIED')
        if key in self.overrides:return Session(key,True,self._intervals(day,self.overrides[key]))
        if day.weekday()>=5:return Session(key,True,())
        if any(a<=day<=b for a,b in self.unknown):return Session(key,False,(),'HOLIDAY_SCHEDULE_UNVERIFIED')
        if self.unverified_expiry_fridays and day.month in (3,6,9,12) and day.weekday()==4 and 15<=day.day<=21:
            return Session(key,False,(),'CONTRACT_EXPIRY_SCHEDULE_UNVERIFIED')
        return Session(key,True,self._intervals(day,self.regular))

    def previous_session(self,day):
        day=date.fromisoformat(day) if isinstance(day,str) else day
        for offset in range(1,32):
            session=self.session(day-timedelta(days=offset))
            if not session.verified or session.intervals:return session
        return Session(day.isoformat(),False,(),'NO_PRIOR_SESSION')

    def expected(self,start,end):
        start,end=stamp(start),stamp(end)
        if end<start or end-start>timedelta(days=35):raise ValueError('Invalid coverage interval')
        if end==start:return set(),()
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
                while (minute+1)*60<=right.timestamp():expected.add(minute);minute+=1
            day+=timedelta(days=1)
        return expected,tuple(unknown)

@lru_cache(maxsize=1)
def default_calendar():
    path=Path(__file__).resolve().parent.parent/'calendar-coverage.json'
    try:
        with path.open('rb') as source:payload=source.read(MAX_POLICY_BYTES+1)
        if len(payload)>MAX_POLICY_BYTES:raise ValueError('Calendar policy is too large')
        return CoverageCalendar(json.loads(payload.decode('utf-8')),require_evidence=True)
    except (OSError,UnicodeError,json.JSONDecodeError,ValueError,TypeError,KeyError,OverflowError,RecursionError):
        return CoverageCalendar({'version':'unavailable-calendar','timezone':'America/New_York',
            'valid_from':'2000-01-01','valid_through':'2100-12-31','regular_intervals':[],
            'unavailable':True})
