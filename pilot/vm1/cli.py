"""CLI: ``python -m vm1 <run|synthetic|report>``.

* run        live discovery (free keyless sources only) + own-site research on the real network.
* synthetic  pipeline check on FICTIONAL fixtures, fully offline. Never a finding.
* report     regenerate report.md for a finished run, optionally with human labels.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .discovery import ApiClient, DiscoveryBlocked, build_adapters
from .fetch import PoliteFetcher
from .guard import PaidApiBlocked, SpendLedger
from .pipeline import RunConfig, run_pipeline
from .policy import PolicyError, load_policy, summarize
from .report import write_report

ROOT = Path(__file__).resolve().parent.parent


def _icp(path: str):
    return load_policy(path)


def _pick_from_run(run_dir: str, names: str | None, domains: str | None):
    from .discovery import Candidate
    rd = Path(run_dir)
    rows = json.loads((rd / "candidates.json").read_text(encoding="utf-8"))
    want_n = [n.strip().casefold() for n in (names or "").split(",") if n.strip()]
    want_d = [d.strip().casefold() for d in (domains or "").split(",") if d.strip()]
    if not want_n and not want_d:
        picked = rows
    else:
        picked, missing = [], []
        for n in want_n:
            hit = [r for r in rows if r["name"].casefold() == n] or [r for r in rows if n in r["name"].casefold()]
            (picked.append(hit[0]) if len(hit) == 1 else missing.append(f"{n!r} ({len(hit)} matches)"))
        for d in want_d:
            hit = [r for r in rows if (r.get("domain") or "").casefold() == d]
            (picked.append(hit[0]) if hit else missing.append(f"{d!r} (not found)"))
        if missing:
            raise SystemExit("could not resolve in candidates.json: " + ", ".join(missing))
    return [Candidate(**r) for r in picked]


def _dev_snapshot_cmd(a) -> int:
    from .snapshot import (RecordingTransport, ReplayAdapter, ReplayFetcher, SnapshotMissing, SnapshotStale,
                           SnapshotStore, capture, check_fresh)
    from .fetch import PinnedTransport
    store = SnapshotStore(a.out if a.cmd == "capture" else a.snapshots)
    if a.cmd == "capture":
        if a.from_run:
            cands = _pick_from_run(a.from_run, a.names, a.domains)
        elif a.manual_csv:
            from .discovery import ManualCsvAdapter
            cands = ManualCsvAdapter(a.manual_csv).discover()
        else:
            raise SystemExit("capture needs --manual-csv or --from-run")
        fetcher = PoliteFetcher(RecordingTransport(PinnedTransport(), store), min_delay=a.min_delay)
        man = capture(cands, fetcher, store, capture_pages=a.capture_pages, label=a.label, policy=a.policy)
        ok = sum(1 for c in man["companies"] if c["homepage_ok"])
        print(f"captured {len(man['companies'])} companies ({ok} homepages ok) -> {store.root}")
        print("snapshots are LOCAL, REDACTED, third-party page copies: keep them out of git and do not share them.")
        return 0
    try:
        man = check_fresh(store, None if a.allow_stale else a.max_age_days)
    except SnapshotStale as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 5
    fetcher = ReplayFetcher(store, strict=not a.collect_missing)
    cfg = RunConfig(icp=a.policy, out_dir=Path(a.out), mode="replay", max_candidates=len(man["candidates"]),
                    max_research=len(man["candidates"]),  # replay re-researches the captured set only
                    max_secondary=a.max_secondary,
                    extra={"replay": {"capture_id": man["capture_id"], "captured_at": man["started_at"],
                                      "capture_ended_at": man["ended_at"], "snapshot_dir": str(store.root)}})
    out_root = Path(a.out)
    before = set(out_root.iterdir()) if out_root.exists() else set()
    try:
        result = run_pipeline(cfg, [ReplayAdapter(store)], fetcher, SpendLedger())
    except SnapshotMissing as exc:
        import shutil
        for d in (set(out_root.iterdir()) - before if out_root.exists() else set()):  # no half-finished run left behind
            if d.is_dir() and not (d / "companies.json").exists():
                shutil.rmtree(d, ignore_errors=True)
        print(f"REPLAY FAILED (nothing was fetched or invented): {exc}", file=sys.stderr)
        return 4
    report = write_report(result["run_dir"], None)
    print(f"REPLAY (network disabled) run dir: {result['run_dir']}\nreport:  {report}")
    if fetcher.missing:
        print(f"INCOMPLETE: {len(fetcher.missing)} uncaptured page(s):", file=sys.stderr)
        for u in fetcher.missing:
            print(f"  - {u}", file=sys.stderr)
        return 4
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vm1", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="live run (free keyless sources only)")
    r.add_argument("--icp", default=str(ROOT / "icp" / "frontend-studio.json"))
    r.add_argument("--out", default=str(ROOT / "runs"))
    r.add_argument("--sources", default="wikidata", help="comma list: pickanagency,wikidata,wikidata_companies,drupal_org,openstreetmap,manual_csv,directory_seed")
    r.add_argument("--ack-overpass-terms", action="store_true",
                   help="confirm you read the Overpass public-instance policy (needed for openstreetmap)")
    r.add_argument("--pickanagency-profile", default="legacy", choices=["legacy", "complementary"],
                   help="PickAnAgency query set (3 bounded requests either way). 'legacy' is the default; "
                        "'complementary' is an UNMEASURED hypothesis, compare per-query yield before adopting")
    r.add_argument("--manual-csv", help="name,url CSV; labelled MANUAL, excluded from autonomous metrics")
    r.add_argument("--directory-seed-csv",
                   help="manually reviewed directory seed CSV (name,url[,directory_id,listing_url]); keeps directory "
                        "attribution, dedupes by domain, labelled MANUAL, excluded from autonomous metrics")
    r.add_argument("--directory-source", help="catalog directory id for rows without a directory_id column")
    r.add_argument("--source-catalog", help="source catalog JSON (default: pilot/source_catalog.json)")
    r.add_argument("--max-candidates", type=int, default=40,
                   help="companies to get ASSESSED; inaccessible/excluded attempts are backfilled")
    r.add_argument("--max-research", type=int, default=None,
                   help="hard cap on research attempts including backfill (default: max-candidates + 50%%)")
    r.add_argument("--seed", default="vm1-pilot-1")
    r.add_argument("--min-delay", type=float, default=2.0, help="seconds between requests to one host")
    r.add_argument("--labels", help="human labels CSV to include in the report")

    sd = sub.add_parser("seed-directory", help="OFFLINE: ingest a manually reviewed directory seed CSV "
                                               "(attribution + domain dedupe); no network, no qualification")
    sd.add_argument("--csv", required=True, help="name,url[,directory_id,listing_url] CSV")
    sd.add_argument("--directory-source", help="catalog directory id for rows without a directory_id column")
    sd.add_argument("--source-catalog", help="source catalog JSON (default: pilot/source_catalog.json)")
    sd.add_argument("--out", required=True, help="output directory for seeds, occurrence log and summary")

    s = sub.add_parser("synthetic", help="offline pipeline check on fictional fixtures")
    s.add_argument("--icp", default=str(ROOT / "icp" / "frontend-studio.json"))
    s.add_argument("--out", default=str(ROOT / "runs"))

    c = sub.add_parser("capture", help="DEV: fetch pages politely and store redacted local snapshots (no findings)")
    c.add_argument("--out", required=True, help="snapshot directory (git-ignored), e.g. snapshots/seven")
    c.add_argument("--icp", default=str(ROOT / "icp" / "frontend-studio.json"))
    c.add_argument("--manual-csv", help="name,url CSV")
    c.add_argument("--from-run", help="existing run dir whose candidates.json/companies.json supplies the companies")
    c.add_argument("--names", help="comma list of company names to pick from --from-run (case-insensitive)")
    c.add_argument("--domains", help="comma list of domains to pick from --from-run")
    c.add_argument("--capture-pages", type=int, default=8, help="secondary pages stored per company (superset of the 4 fetched in a normal run)")
    c.add_argument("--min-delay", type=float, default=2.0)
    c.add_argument("--label", default="")

    rv = sub.add_parser("replay", help="DEV: re-run the pipeline on captured snapshots with networking disabled")
    rv.add_argument("--snapshots", required=True)
    rv.add_argument("--icp", default=str(ROOT / "icp" / "frontend-studio.json"))
    rv.add_argument("--out", default=str(ROOT / "runs"))
    rv.add_argument("--collect-missing", action="store_true",
                    help="do not abort on an uncaptured page: record every missing page, finish, then exit non-zero")
    rv.add_argument("--max-age-days", type=float, default=30.0)
    rv.add_argument("--allow-stale", action="store_true")
    rv.add_argument("--max-secondary", type=int, default=4)

    rq = sub.add_parser("requalify", help="OFFLINE: re-score a saved run's evidence under a new ICP (not fresh research)")
    rq.add_argument("--from-run", required=True, help="existing VM1 run directory containing companies.json")
    rq.add_argument("--icp", required=True, help="new ICP policy JSON file")
    rq.add_argument("--out", default=str(ROOT / "runs"), help="output run directory root")

    val = sub.add_parser("validate-icp", help="validate and summarize an ICP JSON policy (offline)")
    val.add_argument("path", help="path to schema v1 or legacy flat ICP JSON")

    dc = sub.add_parser("discover", help="live DISCOVERY ONLY (keyless adapters, bounded); no company website is "
                                         "fetched. Writes pool.json for `discovery-benchmark`")
    dc.add_argument("--icp", default=str(ROOT / "icp" / "frontend-studio-worldwide.json"))
    dc.add_argument("--out", default=str(ROOT / "runs"))
    dc.add_argument("--sources", default="pickanagency", help="comma list of keyless sources")
    dc.add_argument("--ack-overpass-terms", action="store_true")
    dc.add_argument("--pickanagency-profile", default="legacy", choices=["legacy", "complementary"])
    dc.add_argument("--label", default="discovery", help="suffix for the run directory name (e.g. the arm name)")

    db = sub.add_parser("discovery-benchmark", help="OFFLINE: discovery yield, unique coverage and human-labelled "
                                                    "precision from saved pool.json files (no network)")
    db.add_argument("--pool", action="append", required=True, metavar="ARM=PATH",
                    help="candidate pool JSON (a run's pool.json, or a local pickanagency-candidates file); repeat "
                         "for several arms, e.g. legacy=runs/A/pool.json complementary=runs/B/pool.json")
    db.add_argument("--manifest", action="append", default=[], metavar="ARM=PATH",
                    help="optional run manifest.json for an arm (exact per-query adapter yield)")
    db.add_argument("--labels", help="HUMAN labels CSV: domain,label(relevant|not_relevant|unsure)[,labeler,reviewed_on,notes]")
    db.add_argument("--icp", default=str(ROOT / "icp" / "frontend-studio-worldwide.json"))
    db.add_argument("--seed", default="vm1-pilot-1")
    db.add_argument("--out", required=True, help="output directory for discovery_benchmark.json/.md")
    db.add_argument("--labels-template", action="store_true", help="also write labels_template.csv for human review")
    db.add_argument("--synthetic", action="store_true", help="mark the input as fictional (banner in the report)")

    rp = sub.add_parser("report", help="regenerate report.md for a run")
    rp.add_argument("--run", required=True)
    rp.add_argument("--labels")

    a = p.parse_args(argv)

    if a.cmd == "validate-icp":
        try:
            print(summarize(_icp(a.path)))
            return 0
        except PolicyError as exc:
            print(f"INVALID ICP: {exc}", file=sys.stderr)
            return 2

    if a.cmd in ("run", "synthetic", "capture", "replay", "requalify", "discover"):
        try:
            a.policy = _icp(a.icp)
        except PolicyError as exc:
            print(f"INVALID ICP: {exc}", file=sys.stderr)
            return 2

    if a.cmd == "report":
        print(write_report(a.run, a.labels))
        return 0

    if a.cmd == "discover":
        from .discover_only import discover_only
        try:
            names = [n for n in a.sources.split(",") if n.strip()]
            adapters = build_adapters(names, client=ApiClient(), ack_overpass_terms=a.ack_overpass_terms,
                                      worldwide=a.policy.geography.exclude_india,
                                      pickanagency_profile=a.pickanagency_profile)
        except PaidApiBlocked as exc:
            print(f"BLOCKED (paid/keyed source refused): {exc}", file=sys.stderr)
            return 2
        except DiscoveryBlocked as exc:
            print(f"BLOCKED: {exc}", file=sys.stderr)
            return 3
        res = discover_only(adapters, a.out, a.policy, a.label)
        print(f"discovery only: {res['run_dir']} (pool {len(res['pool'])}; no company website fetched; $0)")
        for st in res["manifest"]["discovery_status"]:
            print(f"  {st['adapter']}: {st['status']} {st['count']}" + (f" - {st.get('reason')}" if st.get("reason") else ""))
        return 0

    if a.cmd == "discovery-benchmark":
        from . import discovery_benchmark as bench

        def pairs(items):
            out = {}
            for item in items:
                name, sep, path = item.partition("=")
                if not sep or not name or not path:
                    raise SystemExit(f"expected ARM=PATH, got {item!r}")
                out[name] = path
            return out
        try:
            arms = {n: bench.load_pool(path) for n, path in pairs(a.pool).items()}
            manifests = {n: json.loads(Path(path).read_text(encoding="utf-8")) for n, path in pairs(a.manifest).items()}
            labels, info = bench.read_labels(a.labels)
            policy = _icp(a.icp)
        except (OSError, ValueError, PolicyError) as exc:
            print(f"BENCHMARK INPUT ERROR: {exc}", file=sys.stderr)
            return 2
        result = bench.run_benchmark(arms, policy, labels, info, seed=a.seed, manifests=manifests,
                                     force_synthetic=a.synthetic)
        paths = bench.write_outputs(result, a.out)
        if a.labels_template:
            bench.labels_template(Path(a.out) / "labels_template.csv", arms)
        print(f"discovery benchmark: {paths['markdown']}")
        for n in result["notices"]:
            print(f"NOTE: {n}")
        return 0

    if a.cmd == "seed-directory":
        from .directory_seed import (DEFAULT_CATALOG, CatalogError, ingest_rows, load_catalog, read_seed_rows,
                                     write_seed_artifacts)
        try:
            catalog = load_catalog(a.source_catalog or DEFAULT_CATALOG)
            result = ingest_rows(read_seed_rows(a.csv), catalog,
                                 default_directory=(a.directory_source or "").strip().lower() or None)
        except (CatalogError, DiscoveryBlocked) as exc:
            print(f"BLOCKED: {exc}", file=sys.stderr)
            return 3
        write_seed_artifacts(a.out, result)
        print(f"directory seed ingest (offline, no network): {result.stats}")
        print(f"artifacts: {a.out}  (manual input; not autonomous discovery; not qualification evidence)")
        return 0

    if a.cmd == "requalify":
        from .requalify import requalify_run
        try:
            directory = requalify_run(a.from_run, a.policy, a.out)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"REQUALIFY FAILED: {exc}", file=sys.stderr)
            return 3
        print(f"OFFLINE REQUALIFICATION (no network/discovery): {directory}")
        print(f"report: {directory / 'report.md'}")
        return 0

    if a.cmd in ("capture", "replay"):
        return _dev_snapshot_cmd(a)

    ledger = SpendLedger()
    try:
        if a.cmd == "synthetic":
            from .fixture import build_synthetic
            world = ROOT / "fixtures" / "synthetic" / "world.json"
            adapters, fetcher = build_synthetic(world)
            cfg = RunConfig(icp=a.policy, out_dir=Path(a.out), mode="synthetic_fixture")
        else:
            names = [n for n in a.sources.split(",") if n.strip()]
            if a.manual_csv and "manual_csv" not in names:
                names.append("manual_csv")
            if a.directory_seed_csv and "directory_seed" not in names:
                names.append("directory_seed")
            adapters = build_adapters(names, client=ApiClient(), ack_overpass_terms=a.ack_overpass_terms,
                                      manual_csv=a.manual_csv, worldwide=a.policy.geography.exclude_india,
                                      directory_seed_csv=a.directory_seed_csv, directory_source=a.directory_source,
                                      source_catalog=a.source_catalog,
                                      pickanagency_profile=a.pickanagency_profile)
            fetcher = PoliteFetcher(min_delay=a.min_delay)
            cfg = RunConfig(icp=a.policy, out_dir=Path(a.out), mode="live",
                            max_candidates=a.max_candidates, max_research=a.max_research, seed=a.seed)
    except PaidApiBlocked as exc:
        print(f"BLOCKED (paid/keyed source refused): {exc}", file=sys.stderr)
        return 2
    except DiscoveryBlocked as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 3

    result = run_pipeline(cfg, adapters, fetcher, ledger)
    labels = getattr(a, "labels", None)
    report = write_report(result["run_dir"], labels)
    man = result["manifest"]
    print(f"run dir: {result['run_dir']}\nreport:  {report}")
    print(f"discovery: {[(d['adapter'], d['status']) for d in man['discovery_status']]}")
    print(f"counts: {man['counts']}  paid spend: ${man['paid_api_spend_usd']:.2f}")
    return 0
