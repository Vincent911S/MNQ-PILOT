"""Bounded public research discovery. Proposals cannot modify a running policy."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import uuid

from .learned_data import write_json,sha256_file
from .news_context import FeedSource,fetch_feed,parse_feed
from .research_team_evidence import read_json

SOURCE=FeedSource('arxiv-qfin-tr','arXiv q-fin.TR','https://rss.arxiv.org/rss/q-fin.TR',
                  ('rss.arxiv.org',),min_poll_seconds=86400,max_calls_per_day=1,max_items=20)


def discover(root, *, fetch=fetch_feed, now=None):
    now=now or datetime.now(timezone.utc)
    folder=Path(root)/'reports'/'strategy-discovery';folder.mkdir(parents=True,exist_ok=True)
    day=now.strftime('%Y-%m-%d');reservation=folder/(day+'-reservation.json')
    if reservation.exists():return {'status':'daily_limit','orders_enabled':False}
    # Exclusive durable reservation is retained on timeout/failure too.
    try:
        write_json(reservation,{'source':SOURCE.url,'requested_at':now.isoformat(),'orders_enabled':False})
    except FileExistsError:
        return {'status':'daily_limit','orders_enabled':False}
    run=folder/(day+'-'+uuid.uuid4().hex[:8]);run.mkdir()
    try:
        raw,received=fetch(SOURCE)
        (run/'source.xml').write_bytes(raw)
        docs=parse_feed(raw,SOURCE,received)
        proposals=[{'source':d,'status':'unreviewed_hypothesis','profitability':'unverified',
            'method_changes_allowed':False,'required_tests':['MNQ applicability and implementability review',
                'cost-aware baseline and component ablations','chronological holdout and forward shadow'],
            'note':'Publisher claims are not established MNQ performance; never execute source code.'} for d in docs]
        result={'status':'captured','available_at':received.isoformat(),'source_sha256':sha256_file(run/'source.xml'),
                'proposals':proposals,'orders_enabled':False,'automatic_promotion':False}
    except Exception as exc:
        result={'status':'failed','error_type':type(exc).__name__,'orders_enabled':False}
    write_json(run/'report.json',result)
    return result


def queue_status(root):
    folder=Path(root)/'reports/strategy-discovery'
    paths=sorted(folder.glob('*/report.json'),reverse=True)[:1]
    if not paths:return {'status':'not_started','proposals':0,'automatic_promotion':False}
    try:
        doc,_=read_json(paths[0],256000)
        return {'status':doc['status'],'available_at':doc.get('available_at'),
                'proposals':len(doc.get('proposals',[])),'automatic_promotion':False,
                'basis':'unreviewed_publication_claims_not_validated_strategies'}
    except (ValueError,OSError,KeyError):return {'status':'invalid','proposals':0,'automatic_promotion':False}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    result=discover(Path(__file__).resolve().parents[1])
    print('Strategy discovery:',result['status'],'— research queue only; no trading changes.')


if __name__=='__main__':main()
