"""Command-line interface for the cruise price tracker."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .adapters import select_adapter
from .adapters.base import build_http_session, current_rome_date_and_iso
from .config import DEFAULT_CONFIG_PATH, load_cruises_config
from .finder import find_cruise_offers
from .models import PriceSnapshot
from .storage import (
    DEFAULT_DATA_DIR,
    DEFAULT_DOCS_DATA_DIR,
    load_history,
    save_all,
    upsert_snapshot,
)


def cmd_run(args: argparse.Namespace) -> int:
    """Run price collection for all enabled cruises."""
    cruises = load_cruises_config(args.config)
    enabled = [c for c in cruises if c.enabled]
    if args.only:
        only_set = set(args.only)
        enabled = [c for c in enabled if c.id in only_set]

    if not enabled:
        print("Nessuna crociera abilitata da monitorare.")
        return 0

    data_dir = Path(args.data_dir)
    docs_data_dir = None if args.no_docs_sync else Path(args.docs_data_dir)
    history = load_history(data_dir / "history.json")
    session = build_http_session()
    adapter_cache: dict[type, object] = {}

    ok_count = 0
    err_count = 0

    for cruise in enabled:
        print(f"[{cruise.id}] Controllo {cruise.name} ({cruise.departure_date or 'auto'})...")
        try:
            adapter = select_adapter(cruise, session=session)
            cls = type(adapter)
            if cls in adapter_cache:
                adapter = adapter_cache[cls]  # type: ignore[assignment]
            else:
                adapter_cache[cls] = adapter
            snapshot = adapter.fetch_snapshot(cruise)
        except Exception as exc:
            obs_date, ts = current_rome_date_and_iso()
            snapshot = PriceSnapshot(
                date=obs_date,
                timestamp=ts,
                cruise_id=cruise.id,
                cruise_name=cruise.name,
                company=cruise.company,
                source_url=cruise.url,
                departure_date=cruise.departure_date,
                status="error",
                available=False,
                error=str(exc),
            )

        upsert_snapshot(history, cruise, snapshot)
        if snapshot.status == "ok":
            ok_count += 1
            cab = snapshot.cabin_prices
            print(
                f"  -> OK: {snapshot.price_eur} EUR | "
                f"Int={cab.interior} Est={cab.exterior} Balc={cab.balcony} Suite={cab.suite} | "
                f"Partenza={snapshot.departure_date} ({snapshot.departure_port or '?'})"
            )
        elif snapshot.status in ("sold_out", "not_found"):
            ok_count += 1
            print(f"  -> {snapshot.status.upper()}: {snapshot.error or 'Non disponibile'}")
        else:
            err_count += 1
            print(f"  -> ERRORE: {snapshot.error}", file=sys.stderr)

    history_path, csv_path = save_all(history, data_dir=data_dir, docs_data_dir=docs_data_dir)
    print(f"\nCompletato: {ok_count} riuscite, {err_count} errori.")
    print(f"Salvato storico in {history_path} e {csv_path}")

    # Do not fail CI if at least one cruise succeeded, unless --strict is passed
    if args.strict and err_count > 0:
        return 1
    if ok_count == 0 and err_count > 0:
        return 1
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """List configured cruises."""
    cruises = load_cruises_config(args.config)
    for c in cruises:
        state = "ON " if c.enabled else "OFF"
        print(f"[{state}] {c.id}: {c.name} ({c.company}, partenza={c.departure_date or 'auto'})")
        print(f"      {c.url}")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    """Search cruise URLs and summer departure dates on Crocierissime."""
    results = find_cruise_offers(
        company=args.company,
        month=args.month,
        query=args.query,
        limit=args.limit,
    )
    if not results:
        print("Nessuna crociera trovata con questi filtri.")
        return 0

    for item in results:
        print(f"- {item['slug']}")
        print(f"  URL: {item['url']}")
        deps = item["departures"]
        if deps:
            preview = ", ".join(
                f"{d['date']} ({d['price_eur']} EUR)" for d in deps[:8]
            )
            more = f" (+{len(deps) - 8} altre)" if len(deps) > 8 else ""
            print(f"  Partenze: {preview}{more}")
        else:
            print("  Partenze: nessuna attiva trovata")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tracker",
        description="Monitoraggio giornaliero prezzi crociere MSC & Costa.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Esegue il controllo prezzi di oggi.")
    p_run.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    p_run.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    p_run.add_argument("--docs-data-dir", default=str(DEFAULT_DOCS_DATA_DIR))
    p_run.add_argument("--no-docs-sync", action="store_true")
    p_run.add_argument("--only", nargs="*", help="Esegue solo questi ID crociera.")
    p_run.add_argument("--strict", action="store_true", help="Fallisce se anche una crociera da errore.")
    p_run.set_defaults(func=cmd_run)

    p_list = sub.add_parser("list", help="Mostra le crociere configurate.")
    p_list.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    p_list.set_defaults(func=cmd_list)

    p_search = sub.add_parser("search", help="Cerca URL e date estive su Crocierissime.")
    p_search.add_argument("--company", choices=["msc", "costa"], help="Filtra compagnia.")
    p_search.add_argument("--month", help="Mese (es. luglio, agosto, giugno-06).")
    p_search.add_argument("--query", help="Parola chiave nello slug URL (es. smeralda, divina).")
    p_search.add_argument("--limit", type=int, default=8)
    p_search.set_defaults(func=cmd_search)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
