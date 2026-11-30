import os
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from sqlalchemy import Boolean, Column, Date, Float, Integer, String, create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker


APP_DIR = Path(__file__).resolve().parent
DEFAULT_DB_URL = f"sqlite:///{APP_DIR / 'budget_app.sqlite3'}"
DATABASE_URL = os.getenv("BUDGET_DATABASE_URL", DEFAULT_DB_URL)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String(160), nullable=False, unique=True)
    password_hash = Column(String(255), nullable=False)
    birth_date = Column(Date, nullable=True)
    gender = Column(String(40), default="")
    phone = Column(String(40), default="")
    created_at = Column(Date, default=date.today)
    trial_ends_at = Column(Date, nullable=True)
    subscription_status = Column(String(40), default="trial")
    subscription_plan = Column(String(40), default="")
    subscription_ends_at = Column(Date, nullable=True)
    last_payment_at = Column(Date, nullable=True)


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False, default=1)
    name = Column(String(120), nullable=False)
    kind = Column(String(20), nullable=False)  # Depense / Revenu


class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False, default=1)
    name = Column(String(80), nullable=False)
    initial_balance = Column(Float, default=0.0)
    current_balance = Column(Float, default=0.0)


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False, default=1)
    tx_date = Column(Date, nullable=False)
    amount = Column(Float, nullable=False)
    tx_type = Column(String(20), nullable=False)
    category = Column(String(120), nullable=False)
    account = Column(String(80), nullable=False)
    comment = Column(String(255), default="")
    is_debt = Column(Boolean, default=False)
    debt_direction = Column(String(40), default="")
    project_tag = Column(String(80), default="")
    source = Column(String(40), default="manuel")
    recurring_id = Column(Integer, nullable=True)
    recurring_month = Column(String(7), default="")
    transfer_group = Column(String(80), default="")
    transfer_account = Column(String(80), default="")


class RecurringTemplate(Base):
    __tablename__ = "recurring_templates"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False, default=1)
    active = Column(Boolean, default=True)
    name = Column(String(120), nullable=False)
    day = Column(Integer, nullable=False)
    amount = Column(Float, nullable=False)
    tx_type = Column(String(20), nullable=False)
    category = Column(String(120), nullable=False)
    account = Column(String(80), nullable=False)
    comment = Column(String(255), default="")
    start_month = Column(String(7), nullable=False)
    end_month = Column(String(7), default="")
    is_debt = Column(Boolean, default=False)
    debt_direction = Column(String(40), default="")
    project_tag = Column(String(80), default="")


class MonthlyBudget(Base):
    __tablename__ = "monthly_budgets"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False, default=1)
    month = Column(String(7), nullable=False)
    category = Column(String(120), nullable=False)
    planned = Column(Float, default=0.0)


class IncomeBudget(Base):
    __tablename__ = "income_budgets"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False, default=1)
    month = Column(String(7), nullable=False)
    category = Column(String(120), nullable=False)
    planned = Column(Float, default=0.0)


class SavingsGoal(Base):
    __tablename__ = "savings_goals"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False, default=1)
    name = Column(String(120), nullable=False)
    target_amount = Column(Float, default=0.0)
    current_amount = Column(Float, default=0.0)
    target_date = Column(Date, nullable=True)
    category = Column(String(120), default="")
    status = Column(String(40), default="Actif")


def create_all():
    Base.metadata.create_all(bind=engine)
    ensure_schema()


def _table_columns(inspector, table_name):
    return {column["name"] for column in inspector.get_columns(table_name)}


def _sqlite_account_has_global_unique(conn):
    indexes = conn.execute(text("PRAGMA index_list(accounts)")).mappings().all()
    for index in indexes:
        if not index.get("unique"):
            continue
        columns = conn.execute(text(f"PRAGMA index_info({index['name']})")).mappings().all()
        if [column["name"] for column in columns] == ["name"]:
            return True
    return False


def _rebuild_accounts_table(columns):
    legacy_table = "accounts_legacy_migration"
    select_columns = [column for column in ["id", "user_id", "name", "initial_balance", "current_balance"] if column in columns]

    with engine.begin() as conn:
        rows = conn.execute(text(f"SELECT {', '.join(select_columns)} FROM accounts")).mappings().all()
        conn.execute(text(f"DROP TABLE IF EXISTS {legacy_table}"))
        conn.execute(text(f"ALTER TABLE accounts RENAME TO {legacy_table}"))
        conn.execute(
            text(
                """
                CREATE TABLE accounts (
                    id INTEGER NOT NULL PRIMARY KEY,
                    user_id INTEGER NOT NULL DEFAULT 1,
                    name VARCHAR(80) NOT NULL,
                    initial_balance FLOAT DEFAULT 0,
                    current_balance FLOAT DEFAULT 0
                )
                """
            )
        )
        for row in rows:
            initial_balance = row.get("initial_balance")
            if initial_balance is None:
                initial_balance = row.get("current_balance", 0) or 0
            current_balance = row.get("current_balance")
            if current_balance is None:
                current_balance = initial_balance
            conn.execute(
                text(
                    """
                    INSERT INTO accounts (id, user_id, name, initial_balance, current_balance)
                    VALUES (:id, :user_id, :name, :initial_balance, :current_balance)
                    """
                ),
                {
                    "id": row["id"],
                    "user_id": row.get("user_id") or 1,
                    "name": row["name"],
                    "initial_balance": initial_balance,
                    "current_balance": current_balance,
                },
            )
        conn.execute(text(f"DROP TABLE {legacy_table}"))


def _add_column_if_missing(table_name, columns, ddl):
    if ddl["name"] not in columns:
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {ddl['sql']}"))


def ensure_schema():
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    if "users" in table_names:
        user_columns = _table_columns(inspector, "users")
        _add_column_if_missing("users", user_columns, {"name": "created_at", "sql": "created_at DATE"})
        _add_column_if_missing("users", user_columns, {"name": "trial_ends_at", "sql": "trial_ends_at DATE"})
        _add_column_if_missing("users", user_columns, {"name": "subscription_status", "sql": "subscription_status VARCHAR(40) DEFAULT 'trial'"})
        _add_column_if_missing("users", user_columns, {"name": "subscription_plan", "sql": "subscription_plan VARCHAR(40) DEFAULT ''"})
        _add_column_if_missing("users", user_columns, {"name": "subscription_ends_at", "sql": "subscription_ends_at DATE"})
        _add_column_if_missing("users", user_columns, {"name": "last_payment_at", "sql": "last_payment_at DATE"})

    if "accounts" in table_names:
        account_columns = _table_columns(inspector, "accounts")
        if DATABASE_URL.startswith("sqlite"):
            with engine.begin() as conn:
                needs_rebuild = _sqlite_account_has_global_unique(conn)
            if needs_rebuild or "initial_balance" not in account_columns or "user_id" not in account_columns:
                _rebuild_accounts_table(account_columns)
                inspector = inspect(engine)
                table_names = set(inspector.get_table_names())
                account_columns = _table_columns(inspector, "accounts")
            if "current_balance" not in account_columns:
                with engine.begin() as conn:
                    conn.execute(text("ALTER TABLE accounts ADD COLUMN current_balance FLOAT DEFAULT 0"))
                    conn.execute(text("UPDATE accounts SET current_balance = initial_balance"))
        else:
            _add_column_if_missing("accounts", account_columns, {"name": "user_id", "sql": "user_id INTEGER DEFAULT 1"})
            _add_column_if_missing("accounts", account_columns, {"name": "initial_balance", "sql": "initial_balance FLOAT DEFAULT 0"})
            _add_column_if_missing("accounts", account_columns, {"name": "current_balance", "sql": "current_balance FLOAT DEFAULT 0"})

    owned_tables = ["categories", "transactions", "recurring_templates", "monthly_budgets", "income_budgets"]
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    for table_name in owned_tables:
        if table_name not in table_names:
            continue
        columns = _table_columns(inspector, table_name)
        _add_column_if_missing(table_name, columns, {"name": "user_id", "sql": "user_id INTEGER DEFAULT 1"})

    if "transactions" in table_names:
        tx_columns = _table_columns(inspector, "transactions")
        _add_column_if_missing("transactions", tx_columns, {"name": "recurring_id", "sql": "recurring_id INTEGER"})
        _add_column_if_missing("transactions", tx_columns, {"name": "recurring_month", "sql": "recurring_month VARCHAR(7) DEFAULT ''"})
        _add_column_if_missing("transactions", tx_columns, {"name": "transfer_group", "sql": "transfer_group VARCHAR(80) DEFAULT ''"})
        _add_column_if_missing("transactions", tx_columns, {"name": "transfer_account", "sql": "transfer_account VARCHAR(80) DEFAULT ''"})

    if "savings_goals" in table_names:
        goal_columns = _table_columns(inspector, "savings_goals")
        _add_column_if_missing("savings_goals", goal_columns, {"name": "user_id", "sql": "user_id INTEGER DEFAULT 1"})
        _add_column_if_missing("savings_goals", goal_columns, {"name": "target_amount", "sql": "target_amount FLOAT DEFAULT 0"})
        _add_column_if_missing("savings_goals", goal_columns, {"name": "current_amount", "sql": "current_amount FLOAT DEFAULT 0"})
        _add_column_if_missing("savings_goals", goal_columns, {"name": "target_date", "sql": "target_date DATE"})
        _add_column_if_missing("savings_goals", goal_columns, {"name": "category", "sql": "category VARCHAR(120) DEFAULT ''"})
        _add_column_if_missing("savings_goals", goal_columns, {"name": "status", "sql": "status VARCHAR(40) DEFAULT 'Actif'"})


@contextmanager
def session_scope():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
