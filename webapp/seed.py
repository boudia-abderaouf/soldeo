import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from budget_config import BUDGET_MONTHS, EXPENSE_CATEGORIES, INCOME_CATEGORIES  # noqa: E402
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


PROJECT_CATEGORIES = {"MaisonDZ(construction)", "MaisonFR"}
GENERIC_EXPENSE_CATEGORIES = [name for name in EXPENSE_CATEGORIES if name not in PROJECT_CATEGORIES]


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


def seed_user_data(session, user_id):
    for name in GENERIC_EXPENSE_CATEGORIES:
        add_category_if_missing(session, user_id, name, "Depense")
    for name in INCOME_CATEGORIES:
        add_category_if_missing(session, user_id, name, "Revenu")

    for month in BUDGET_MONTHS:
        for category in GENERIC_EXPENSE_CATEGORIES:
            add_expense_budget_if_missing(session, user_id, month, category, planned=0)
        for category in INCOME_CATEGORIES:
            add_income_budget_if_missing(session, user_id, month, category, planned=0)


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
        for user in users:
            seed_user_data(session, user.id)
    return True


if __name__ == "__main__":
    reset = "--reset" in sys.argv
    seed_database(reset=reset)
    print("Base initialisee")
