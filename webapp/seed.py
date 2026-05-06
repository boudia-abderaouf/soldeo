import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from budget_config import BUDGET_MONTHS  # noqa: E402
from webapp.db import (  # noqa: E402
    Account,
    Category,
    IncomeBudget,
    MonthlyBudget,
    RecurringTemplate,
    Transaction,
    User,
    create_all,
    engine,
    session_scope,
)


CATEGORY_MODEL_EXPENSES = [
    "Alimentation",
    "Cadeaux",
    "Electricité",
    "Restaurant",
    "Habitation",
    "Investissement",
    "Pret accorde",
    "Remboursement paye",
    "Transports",
    "Voyage",
]
CATEGORY_MODEL_INCOMES = ["Salaire", "Remboursement recu", "Argent emprunte"]
DEMO_EXPENSE_CATEGORIES = CATEGORY_MODEL_EXPENSES
DEMO_INCOME_CATEGORIES = CATEGORY_MODEL_INCOMES
DEMO_ACCOUNTS = [("Compte courant", 800), ("Epargne", 1500)]
DEMO_EXPENSE_BUDGETS = {
    "Alimentation": 250,
    "Cadeaux": 60,
    "Electricité": 90,
    "Restaurant": 120,
    "Habitation": 650,
    "Investissement": 100,
    "Pret accorde": 0,
    "Remboursement paye": 0,
    "Transports": 90,
    "Voyage": 100,
}
DEMO_INCOME_BUDGETS = {"Salaire": 1850, "Remboursement recu": 0, "Argent emprunte": 0}


def reset_database():
    db_path = Path(__file__).resolve().parent / "budget_app.sqlite3"
    engine.dispose()
    if db_path.exists():
        db_path.unlink()
    for suffix in [".sqlite3-wal", ".sqlite3-shm"]:
        path = db_path.with_suffix(suffix)
        if path.exists():
            path.unlink()


def assign_legacy_rows(session, user_id, include_placeholder_id=False):
    for model in [Category, Account, Transaction, RecurringTemplate, MonthlyBudget, IncomeBudget]:
        condition = (model.user_id == None) | (model.user_id == 0)  # noqa: E711
        if include_placeholder_id:
            condition = condition | (model.user_id == 1)
        session.query(model).filter(condition).update(
            {model.user_id: user_id},
            synchronize_session=False,
        )


def add_category_if_missing(session, user_id, name, kind):
    exists = (
        session.query(Category)
        .filter(Category.user_id == user_id, Category.name == name, Category.kind == kind)
        .one_or_none()
    )
    if not exists:
        session.add(Category(user_id=user_id, name=name, kind=kind))


def add_expense_budget_if_missing(session, user_id, month, category, planned=0):
    exists = (
        session.query(MonthlyBudget)
        .filter(MonthlyBudget.user_id == user_id, MonthlyBudget.month == month, MonthlyBudget.category == category)
        .one_or_none()
    )
    if not exists:
        session.add(MonthlyBudget(user_id=user_id, month=month, category=category, planned=planned))


def add_income_budget_if_missing(session, user_id, month, category, planned=0):
    exists = (
        session.query(IncomeBudget)
        .filter(IncomeBudget.user_id == user_id, IncomeBudget.month == month, IncomeBudget.category == category)
        .one_or_none()
    )
    if not exists:
        session.add(IncomeBudget(user_id=user_id, month=month, category=category, planned=planned))


def add_account_if_missing(session, user_id, name, initial_balance=0):
    exists = (
        session.query(Account)
        .filter(Account.user_id == user_id, Account.name == name)
        .one_or_none()
    )
    if not exists:
        session.add(Account(user_id=user_id, name=name, initial_balance=initial_balance))


def seed_user_data(session, user_id):
    for name in CATEGORY_MODEL_EXPENSES:
        add_category_if_missing(session, user_id, name, "Depense")
    for name in CATEGORY_MODEL_INCOMES:
        add_category_if_missing(session, user_id, name, "Revenu")

    for month in BUDGET_MONTHS:
        for category in CATEGORY_MODEL_EXPENSES:
            add_expense_budget_if_missing(session, user_id, month, category, planned=0)
        for category in CATEGORY_MODEL_INCOMES:
            add_income_budget_if_missing(session, user_id, month, category, planned=0)


def seed_demo_data(session, user_id):
    for name in DEMO_EXPENSE_CATEGORIES:
        add_category_if_missing(session, user_id, name, "Depense")
    for name in DEMO_INCOME_CATEGORIES:
        add_category_if_missing(session, user_id, name, "Revenu")
    for name, initial_balance in DEMO_ACCOUNTS:
        add_account_if_missing(session, user_id, name, initial_balance)

    for month in BUDGET_MONTHS:
        for category, planned in DEMO_EXPENSE_BUDGETS.items():
            add_expense_budget_if_missing(session, user_id, month, category, planned=planned)
        for category, planned in DEMO_INCOME_BUDGETS.items():
            add_income_budget_if_missing(session, user_id, month, category, planned=planned)

    has_demo_rows = (
        session.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.source == "demo")
        .count()
    )
    if has_demo_rows:
        return

    today = date.today()
    sample_rows = [
        (date(today.year, today.month, 1), 1850, "Revenu", "Salaire", "Compte courant", "Salaire demo"),
        (date(today.year, today.month, 3), -650, "Depense", "Habitation", "Compte courant", "Loyer demo"),
        (date(today.year, today.month, 5), -52.40, "Depense", "Alimentation", "Compte courant", "Courses demo"),
        (date(today.year, today.month, 8), -25, "Depense", "Transports", "Compte courant", "Transport demo"),
    ]
    for tx_date, amount, tx_type, category, account, comment in sample_rows:
        session.add(
            Transaction(
                user_id=user_id,
                tx_date=tx_date,
                amount=amount,
                tx_type=tx_type,
                category=category,
                account=account,
                comment=comment,
                source="demo",
            )
        )


def seed_database(reset=False):
    if reset:
        reset_database()

    create_all()
    with session_scope() as session:
        users = session.query(User).order_by(User.id).all()
        if not users:
            return True

        has_user_one = any(user.id == 1 for user in users)
        assign_legacy_rows(session, users[0].id, include_placeholder_id=not has_user_one)
    return True


if __name__ == "__main__":
    reset = "--reset" in sys.argv
    seed_database(reset=reset)
    print("Base initialisee")
