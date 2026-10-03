"""Operate the standalone bounded M7 research supervisor.

Nothing is started by the application.  Creating/configuring the store, polling a
feed, dispatching a local model job, and registering an M6 proposal are explicit
operator commands.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pilot.news_context import FeedSource
from pilot.research_supervisor import (LocalOllamaAdapter, ResearchSupervisor,
                                       SupervisorConfig, SupervisorError,
                                       SupervisorStore, poll_news_source,
                                       register_proposal_with_m6,
                                       serve_supervisor, supervision_document)


DEFAULT_STORE = Path("data/m7-supervisor.sqlite")
DEFAULT_M6_STORE = Path("data/m7/m6-evidence.sqlite")


def _read_object(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise SupervisorError(f"{path.name} must contain one JSON object")
    return value


def _time(value: str | None) -> datetime | None:
    if value is None:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SupervisorError("timestamps must include a timezone")
    return parsed


def _config(value: dict) -> SupervisorConfig:
    if "schedules" in value:
        value = {**value, "schedules": tuple(value["schedules"])}
    try:
        return SupervisorConfig(**value)
    except TypeError as exc:
        raise SupervisorError("configuration contains missing or unknown fields") from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("init", help="create a disabled owned evidence store")
    configure = subparsers.add_parser("configure", help="apply a strict local JSON configuration")
    configure.add_argument("config", type=Path)
    status = subparsers.add_parser("status", help="print the bounded read-only supervision document")
    status.add_argument("--as-of")
    enqueue = subparsers.add_parser("enqueue", help="enqueue one frozen-input research job")
    enqueue.add_argument("kind", choices=("news_assessment", "post_session_review", "experiment_proposal"))
    enqueue.add_argument("input", type=Path)
    enqueue.add_argument("--not-before")
    enqueue.add_argument("--deadline-seconds", type=int)
    due = subparsers.add_parser("schedule-due", help="enqueue configured UTC schedules due today")
    due.add_argument("--now")
    subparsers.add_parser("run-once", help="claim and run at most one job using the actual UTC clock")
    serve = subparsers.add_parser("serve", help="run the explicit standalone bounded news/job loop")
    serve.add_argument("--poll-seconds", type=float, default=5.0)
    serve.add_argument("--max-iterations", type=int)
    poll = subparsers.add_parser("poll-source", help="poll one explicitly configured HTTPS feed")
    poll.add_argument("source", type=Path)
    reset = subparsers.add_parser("reset-model", help="explicitly clear the uncertain-model circuit lock")
    reset.add_argument("--reason", default="Operator reviewed local runtime after uncertain response")
    imported = subparsers.add_parser("import-m6", help="import one whole verified M6 report summary")
    imported.add_argument("report", type=Path)
    imported.add_argument("--cutoff", required=True)
    register = subparsers.add_parser("register-proposal", help="register a human-selected proposal in M6 evidence")
    register.add_argument("proposal_id")
    register.add_argument("--m6-store", type=Path, default=DEFAULT_M6_STORE)
    return parser


def main() -> None:
    args = _parser().parse_args()
    if args.command == "status":
        print(json.dumps(supervision_document(args.store, _time(args.as_of)), indent=2,
                         allow_nan=False))
        return
    with SupervisorStore(args.store) as store:
        if args.command == "init":
            result = {"status": "disabled", "store": str(args.store)}
        elif args.command == "configure":
            store.configure(_config(_read_object(args.config)))
            result = {"status": "configured", "enabled": store.config().enabled}
        elif args.command == "enqueue":
            job_id = store.enqueue(args.kind, _read_object(args.input),
                                   not_before=_time(args.not_before),
                                   deadline_seconds=args.deadline_seconds)
            result = {"status": "queued", "job_id": job_id}
        elif args.command == "schedule-due":
            jobs = ResearchSupervisor(store).schedule_due(now=_time(args.now))
            result = {"status": "scheduled", "job_ids": jobs}
        elif args.command == "run-once":
            config = store.config()
            adapter = (LocalOllamaAdapter(config.model_name,
                                          local_offline_confirmed=config.local_offline_confirmed)
                       if config.model_enabled else None)
            job_id = ResearchSupervisor(store, adapter).run_once()
            result = {"status": "processed" if job_id else "idle", "job_id": job_id}
        elif args.command == "serve":
            iterations = serve_supervisor(store, poll_interval_seconds=args.poll_seconds,
                                          max_iterations=args.max_iterations)
            result = {"status": "stopped", "iterations": iterations}
        elif args.command == "poll-source":
            raw = _read_object(args.source)
            if set(raw) - set(FeedSource.__dataclass_fields__):
                raise SupervisorError("source configuration contains unknown fields")
            source = FeedSource(**{**raw, "allowed_hosts": tuple(raw["allowed_hosts"])})
            documents = poll_news_source(store, source)
            result = {"status": "available", "source_id": source.source_id,
                      "documents": len(documents)}
        elif args.command == "reset-model":
            # The reason is intentionally not persisted: it may contain local details.
            store.set_model_lock(False)
            result = {"status": "model_lock_cleared"}
        elif args.command == "import-m6":
            import_id = store.import_m6_report(_read_object(args.report), cutoff=_time(args.cutoff))
            result = {"status": "imported", "import_id": import_id}
        else:
            experiment_id, run_id = register_proposal_with_m6(
                store, args.proposal_id, args.m6_store)
            result = {"status": "pending_human_review", "experiment_id": experiment_id,
                      "run_id": run_id, "promotion": False}
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
