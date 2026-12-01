"""Command line entry point for the ledger."""

import argparse
import sys
from datetime import date

from rich.console import Console
from rich.table import Table

from ledger.db import create_tables, get_session
from ledger.reports import balances, net_by_month, spending_by_category
from ledger.storage import (
    add_transaction,
    import_csv,
    load_transactions,
    parse_amount,
    parse_date,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="ledger",
        description="Personal finance ledger stored in SQLite.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_import = sub.add_parser("import", help="Load transactions from a CSV file")
    p_import.add_argument("file", nargs="?", default="data/transactions.csv")

    sub.add_parser("balance", help="Show the balance of each account")
    sub.add_parser("spending", help="Show spending by category")
    sub.add_parser("months", help="Show the net total for each month")

    p_add = sub.add_parser("add", help="Add one transaction")
    p_add.add_argument("account")
    p_add.add_argument("amount")
    p_add.add_argument("category")
    p_add.add_argument("description")
    p_add.add_argument(
        "--date",
        default=None,
        help="Date as YYYY-MM-DD (defaults to today)",
    )

    args = parser.parse_args()
    create_tables()
    with get_session() as session:
        try:
            if args.command == "import":
                added = import_csv(session, args.file)
                print(f"Imported {added} new transaction(s) from {args.file}.")
            elif args.command == "balance":
                for account, total in balances(load_transactions(session)).items():
                    print(f"{account:<10} {total:>10}")
            elif args.command == "months":
                for month, total in net_by_month(load_transactions(session)).items():
                    print(f"{month:<10} {total:>10}")
            elif args.command == "spending":
                table = Table(title="Spending by category")
                table.add_column("Category")
                table.add_column("EUR", justify="right")
                for category, total in spending_by_category(
                    load_transactions(session)
                ).items():
                    table.add_row(category, f"{total:,.2f}")
                Console().print(table)
            elif args.command == "add":
                tx_date = parse_date(args.date) if args.date else date.today()
                add_transaction(
                    session,
                    args.account,
                    parse_amount(args.amount),
                    args.category,
                    args.description,
                    tx_date,
                )
                print("Transaction added.")
        except (ValueError, FileNotFoundError, OSError) as exc:
            print(exc, file=sys.stderr)
            session.rollback()
            raise SystemExit(1) from exc
