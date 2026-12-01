"""Reading and writing transactions: the CSV file and the database."""

import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ledger.db import Account, TransactionRow
from ledger.models import Transaction


def parse_amount(text: str) -> Decimal:
    """Parse money as Decimal. Reject more than two decimal places."""
    try:
        amount = Decimal(str(text).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid amount: {text}") from exc
    if amount.as_tuple().exponent < -2:
        raise ValueError("Amount can have at most two decimal places.")
    return amount.quantize(Decimal("0.01"))


def parse_date(text: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"Invalid date: {text}. Use YYYY-MM-DD.") from exc


def read_csv(path: Path | str) -> list[Transaction]:
    """Reads a CSV file with the columns of a Transaction, one row per transaction."""
    with open(path, newline="") as f:
        return [
            Transaction(
                date=parse_date(row["date"]),
                account=row["account"].strip(),
                description=row["description"].strip(),
                category=row["category"].strip(),
                amount=parse_amount(row["amount"]),
            )
            for row in csv.DictReader(f)
        ]


def find_account(session: Session, name: str) -> Account | None:
    """The account with this name, or None if there is none."""
    return session.scalars(select(Account).where(Account.name == name)).first()


def get_or_create_account(session: Session, name: str) -> Account:
    account = find_account(session, name)
    if account is None:
        account = Account(name=name)
        session.add(account)
        # Flush so the new account has an id before we look for duplicate rows.
        session.flush()
    return account


def import_csv(session: Session, path: Path | str) -> int:
    """Adds the transactions of a CSV file to the database. Returns how many new."""
    added = 0
    for t in read_csv(path):
        account = get_or_create_account(session, t.account)
        exists = session.scalar(
            select(TransactionRow).where(
                TransactionRow.date == t.date,
                TransactionRow.account_id == account.id,
                TransactionRow.description == t.description,
                TransactionRow.category == t.category,
                TransactionRow.amount == t.amount,
            )
        )
        if exists is not None:
            continue
        session.add(
            TransactionRow(
                date=t.date,
                account=account,
                description=t.description,
                category=t.category,
                amount=t.amount,
            )
        )
        added += 1
    session.commit()
    return added


def to_transaction(row: TransactionRow) -> Transaction:
    """The Transaction stored in one row of the table `transactions`."""
    return Transaction(
        date=row.date,
        account=row.account.name,
        description=row.description,
        category=row.category,
        amount=row.amount,
        id=row.id,
    )


def load_transactions(
    session: Session, account: str | None = None, category: str | None = None
) -> list[Transaction]:
    """The transactions in the database, oldest first, of one account or category
    if they are given."""
    query = select(TransactionRow).order_by(TransactionRow.date, TransactionRow.id)
    if account is not None:
        query = query.join(Account).where(Account.name == account)
    if category is not None:
        query = query.where(TransactionRow.category == category)
    return [to_transaction(row) for row in session.scalars(query)]


def get_transaction(session: Session, transaction_id: int) -> Transaction | None:
    """The transaction with this id, or None if there is none."""
    row = session.get(TransactionRow, transaction_id)
    if row is None:
        return None
    return to_transaction(row)


def add_transaction(
    session: Session,
    account_name: str,
    amount: Decimal,
    category: str,
    description: str,
    day: date,
) -> Transaction:
    """Records one transaction in an existing account, and returns it with its id."""
    account = find_account(session, account_name)
    if account is None:
        raise ValueError(f"there is no account called {account_name!r}")
    if amount != round(amount, 2):
        raise ValueError(f"{amount} has more than two decimals")
    row = TransactionRow(
        date=day,
        account=account,
        description=description,
        category=category,
        amount=amount,
    )
    session.add(row)
    session.commit()
    return to_transaction(row)


def delete_transaction(session: Session, transaction_id: int) -> bool:
    """Deletes the transaction with this id. Returns False if there is none."""
    row = session.get(TransactionRow, transaction_id)
    if row is None:
        return False
    session.delete(row)
    session.commit()
    return True
