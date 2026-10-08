"""Observational acceptance projection; never an account authorization source."""


def buildout_readiness(document):
    """Separate available evidence from acceptance, using verified API projections.

    This view cannot certify provider management or promote a model. Even a
    completed campaign and a running shadow observer require external review.
    """
    source = document.get('source') or {}
    pipeline = document.get('pipeline') or {}
    shadow = document.get('shadow') or {}
    references = document.get('references') or {}
    market_status = document.get('status')
    stages = []

    def add(key, title, state, evidence, next_action):
        stages.append(dict(id=key, title=title, state=state,
                           evidence=evidence, next_action=next_action))

    verified_archive = (market_status == 'archived' and source.get('complete_read') is True
                        and source.get('integrity') == 'finalized_bytes_verified')
    current_market = market_status == 'live' and source.get('complete_read') is True
    add('market', 'Market evidence',
        'invalid' if market_status == 'invalid' else 'evidence_available' if verified_archive or current_market else 'pending',
        'Verified archived receipts; not a live-provider check' if verified_archive else
        'Current receipt observations; provider acceptance still requires review' if current_market else
        'No complete current or verified archived receipt projection',
        'Validate a finalized synchronized trade, quote and depth capture')

    sessions = pipeline.get('eligible_sessions')
    sessions = sessions if type(sessions) is int and sessions >= 0 else None
    required = pipeline.get('required_sessions')
    required = required if type(required) is int and required > 0 else None
    campaign_state = pipeline.get('status')
    report = pipeline.get('research_report')
    evaluated = (campaign_state == 'research_only' and isinstance(report, dict)
                 and report.get('status') == 'research_only')
    support = f'{sessions} of {required} required research sessions' if sessions is not None and required else 'No verified session count'
    add('research', 'Research evaluation',
        'invalid' if campaign_state in ('invalid', 'failed') else 'evidence_available' if evaluated else 'pending',
        'Exploratory evaluated report; no model promotion' if evaluated else support,
        'Review chronological evaluation, costs and realistic account simulation' if evaluated else
        'Collect distinct sessions and evaluate the frozen candidate search')

    shadow_state = shadow.get('status')
    count = shadow.get('observations')
    has_shadow = shadow_state in ('observing', 'archived', 'stale') and type(count) is int and count > 0
    add('shadow', 'Frozen-model forward evidence',
        'invalid' if shadow_state == 'invalid' else 'evidence_available' if has_shadow else 'pending',
        f'{count} saved observations; scores and blocked observations both count' if has_shadow else 'No verified frozen-model observations',
        'Review shared sampling policy and fresh-session shadow outcomes; observation counts are not acceptance')

    tv = references.get('tradingview_vwap') or {}
    gamma = references.get('gamma') or {}
    tv_available = tv.get('status') == 'available' and tv.get('source') == 'TradingView' and bool(tv.get('values'))
    gamma_available = gamma.get('status') == 'modeled_context'
    add('context', 'External chart context', 'evidence_available' if tv_available or gamma_available else 'pending',
        f'TradingView VWAP: {"supplied reference" if tv_available else "unavailable"}; options context: {"modeled reference" if gamma_available else "unavailable"}',
        'Supply actual timestamped references; confirm settings, availability and source permissions')

    liquidity = document.get('liquidity') or {}
    depth_status = liquidity.get('status')
    add('depth', 'Depth quality',
        'invalid' if depth_status == 'invalid' else 'evidence_available' if depth_status == 'ready' else 'pending',
        str(liquidity.get('reason') or 'No eligible anonymous depth projection'),
        'Review the preserved depth sequence and recovery evidence; empirical readiness does not verify exchange continuity')

    add('promotion', 'Strategy promotion', 'requires_approval',
        'No neural strategy or trade geometry is authorized by this workspace',
        'Review selected model, entry/exit geometry and versioned evidence before separate approval')
    add('practice', 'Practice certification', 'requires_provider_evidence',
        'Complete provider-managed entry, protection, exit and recovery remain unverified',
        'Use existing deterministic safeguards and exact local arming for a separately controlled certification')
    return dict(schema_version=1, status='not_accepted', mode='research_only',
                execution_authorized=False, promotion_eligible=False,
                next_action=next((stage['next_action'] for stage in stages if stage['state'] == 'invalid'),
                                 next((stage['next_action'] for stage in stages if stage['state'] != 'evidence_available'), stages[-1]['next_action'])),
                stages=stages)
