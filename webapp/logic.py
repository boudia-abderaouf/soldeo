from calendar import monthrange
from collections import defaultdict
from datetime import date

from sqlalchemy import select

from budget_config import BUDGET_MONTHS, DASHBOARD_MONTHS
from webapp.db import Account, Category, IncomeBudget, MonthlyBudget, RecurringTemplate, Transaction


def month_key(value):
    return f"{value.year}-{value.month:02d}"


def current_month():
    return month_key(date.today())


def parse_month(value):
    year, month = value.split("-")
    return int(year), int(month)


def add_month(value):
    year, month = parse_month(value)
    if month == 12:
        return f"{year + 1}-01"
    return f"{year}-{month + 1:02d}"


def iter_months(start_month, end_month):
    month = start_month
    while month <= end_month:
        yield month
        month = add_month(month)


def clamp_to_current(month):
    return min(month, current_month())


def signed_amount(amount, tx_type):
    return -abs(float(amount)) if tx_type == "Depense" else abs(float(amount))


def project_tag_for(category):
    if category == "MaisonDZ(construction)":
        return "MaisonDZ"
    if category == "Investissement":
        return "Investissement"
    return ""


def owned(stmt, model, user_id):
    return stmt.where(model.user_id == user_id)


def tx_to_dict(tx):
    return {
        "id": tx.id,
        "generated": tx.source == "recurrence",
        "date": tx.tx_date,
        "month": month_key(tx.tx_date),
        "amount": float(tx.amount),
        "type": tx.tx_type,
        "category": tx.category,
        "account": tx.account,
        "comment": tx.comment or "",
        "is_debt": bool(tx.is_debt),
        "debt_direction": tx.debt_direction or "",
        "project_tag": tx.project_tag or "",
        "source": tx.source or "manuel",
        "recurring_id": tx.recurring_id,
        "recurring_month": tx.recurring_month or "",
        "transfer_group": tx.transfer_group or "",
        "transfer_account": tx.transfer_account or "",
    }


def generated_recurrence_rows(session, user_id, up_to_month=None, recurring_id=None):
    limit_month = clamp_to_current(up_to_month or current_month())
    rows = []
    stmt = owned(select(RecurringTemplate).order_by(RecurringTemplate.id), RecurringTemplate, user_id)
    if recurring_id is not None:
        stmt = stmt.where(RecurringTemplate.id == recurring_id)
    templates = session.execute(stmt).scalars().all()

    for template in templates:
        if not template.active:
            continue
        start = template.start_month or "0000-00"
        end = template.end_month or "9999-12"
        generation_end = min(end, limit_month)
        if generation_end < start:
            continue

        for month in iter_months(start, generation_end):
            year, month_num = parse_month(month)
            day = min(int(template.day), monthrange(year, month_num)[1])
            tx_date = date(year, month_num, day)
            amount = signed_amount(template.amount, template.tx_type)
            rows.append(
                {
                    "id": f"r-{template.id}-{month}",
                    "generated": True,
                    "recurring_id": template.id,
                    "date": tx_date,
                    "month": month,
                    "amount": amount,
                    "type": template.tx_type,
                    "category": template.category,
                    "account": template.account,
                    "comment": template.comment or template.name,
                    "is_debt": bool(template.is_debt),
                    "debt_direction": template.debt_direction or "",
                    "project_tag": template.project_tag or project_tag_for(template.category),
                    "source": "recurrence",
                }
            )
    return rows


def sync_recurrences(session, user_id, up_to_month=None, recurring_id=None):
    generated = generated_recurrence_rows(session, user_id, up_to_month=up_to_month, recurring_id=recurring_id)
    for row in generated:
        exists = session.execute(
            owned(
                select(Transaction).where(
                    Transaction.source == "recurrence",
                    Transaction.recurring_id == row["recurring_id"],
                    Transaction.recurring_month == row["month"],
                ),
                Transaction,
                user_id,
            )
        ).scalar_one_or_none()
        if exists:
            continue

        session.add(
            Transaction(
                user_id=user_id,
                tx_date=row["date"],
                amount=row["amount"],
                tx_type=row["type"],
                category=row["category"],
                account=row["account"],
                comment=row["comment"],
                is_debt=row["is_debt"],
                debt_direction=row["debt_direction"],
                project_tag=row["project_tag"],
                source="recurrence",
                recurring_id=row["recurring_id"],
                recurring_month=row["month"],
            )
        )


def delete_synced_recurrences(session, user_id, recurring_id):
    rows = session.execute(
        owned(
            select(Transaction).where(Transaction.source == "recurrence", Transaction.recurring_id == recurring_id),
            Transaction,
            user_id,
        )
    ).scalars().all()
    for row in rows:
        session.delete(row)


def generated_recurrences(session, user_id, up_to_month=None):
    return generated_recurrence_rows(session, user_id, up_to_month=up_to_month)


def all_transactions(session, user_id):
    stmt = owned(select(Transaction).order_by(Transaction.tx_date, Transaction.id), Transaction, user_id)
    rows = [tx_to_dict(tx) for tx in session.execute(stmt).scalars()]
    return sorted(rows, key=lambda item: (item["date"], str(item["id"])))


def transactions_for_month(session, user_id, month):
    return [tx for tx in all_transactions(session, user_id) if tx["month"] == month]


def categories(session, user_id, kind=None):
    stmt = owned(select(Category).order_by(Category.kind, Category.name), Category, user_id)
    if kind:
        stmt = owned(select(Category).where(Category.kind == kind).order_by(Category.name), Category, user_id)
    return session.execute(stmt).scalars().all()


def accounts(session, user_id):
    return session.execute(owned(select(Account).order_by(Account.name), Account, user_id)).scalars().all()


def budget_lookup(session, user_id, month):
    rows = session.execute(
        owned(select(MonthlyBudget).where(MonthlyBudget.month == month), MonthlyBudget, user_id)
    ).scalars().all()
    return {row.category: float(row.planned or 0) for row in rows}


def income_budget_lookup(session, user_id, month):
    rows = session.execute(
        owned(select(IncomeBudget).where(IncomeBudget.month == month), IncomeBudget, user_id)
    ).scalars().all()
    return {row.category: float(row.planned or 0) for row in rows}


def month_totals(rows):
    revenus = sum(tx["amount"] for tx in rows if tx["type"] == "Revenu")
    depenses = -sum(tx["amount"] for tx in rows if tx["type"] == "Depense")
    cashflow = revenus - depenses
    savings_rate = cashflow / revenus if revenus else 0
    return {
        "revenus": revenus,
        "depenses": depenses,
        "cashflow": cashflow,
        "savings_rate": savings_rate,
    }


def category_expenses(rows):
    totals = defaultdict(float)
    for tx in rows:
        if tx["type"] == "Depense":
            totals[tx["category"]] += -tx["amount"]
    return dict(sorted(totals.items(), key=lambda item: item[1], reverse=True))


def category_income(rows):
    totals = defaultdict(float)
    for tx in rows:
        if tx["type"] == "Revenu":
            totals[tx["category"]] += tx["amount"]
    return dict(sorted(totals.items(), key=lambda item: item[1], reverse=True))


def category_expenses_by_month(rows):
    result = {}
    for tx in rows:
        if tx["type"] != "Depense" or tx["month"] not in DASHBOARD_MONTHS:
            continue
        category = tx["category"]
        if category not in result:
            result[category] = {month: 0 for month in DASHBOARD_MONTHS}
        result[category][tx["month"]] += -tx["amount"]

    return {
        category: {
            "months": DASHBOARD_MONTHS,
            "values": [monthly_totals[month] for month in DASHBOARD_MONTHS],
            "total": sum(monthly_totals.values()),
        }
        for category, monthly_totals in sorted(
            result.items(),
            key=lambda item: sum(item[1].values()),
            reverse=True,
        )
    }


def account_summary(rows, account_names, balance_rows=None):
    balance_rows = rows if balance_rows is None else balance_rows
    summary = []
    for account in account_names:
        account_name = account.name if hasattr(account, "name") else account
        initial_balance = float(getattr(account, "initial_balance", 0) or 0)
        income = sum(tx["amount"] for tx in rows if tx["account"] == account_name and tx["amount"] > 0)
        expense = -sum(tx["amount"] for tx in rows if tx["account"] == account_name and tx["amount"] < 0)
        balance_income = sum(tx["amount"] for tx in balance_rows if tx["account"] == account_name and tx["amount"] > 0)
        balance_expense = -sum(tx["amount"] for tx in balance_rows if tx["account"] == account_name and tx["amount"] < 0)
        current_balance = initial_balance + balance_income - balance_expense
        summary.append(
            {
                "id": getattr(account, "id", None),
                "account": account_name,
                "initial_balance": initial_balance,
                "current_balance": current_balance,
                "cumulative_income": balance_income,
                "cumulative_expense": balance_expense,
                "income": income,
                "expense": expense,
                "net": income - expense,
                "projected_balance": current_balance,
            }
        )
    return summary


def calendar_month(session, user_id, month):
    year, month_number = parse_month(month)
    _, days_count = monthrange(year, month_number)
    today = date.today()
    days = []
    day_map = {}
    events_by_day = {}

    for day in range(1, days_count + 1):
        day_date = date(year, month_number, day)
        key = day_date.isoformat()
        row = {
            "date": day_date,
            "key": key,
            "day": day,
            "income": 0,
            "expense": 0,
            "events_count": 0,
            "tone": "",
        }
        days.append(row)
        day_map[key] = row
        events_by_day[key] = []

    def add_event(event_date, label, amount, tx_type, category, account, source):
        key = event_date.isoformat()
        if key not in day_map:
            return
        signed = float(amount or 0)
        tone = "upcoming" if event_date > today else ("positive" if signed >= 0 else "negative")
        event = {
            "date": key,
            "label": label,
            "amount": signed,
            "type": tx_type,
            "category": category,
            "account": account,
            "source": source,
            "tone": tone,
        }
        events_by_day[key].append(event)
        day_map[key]["events_count"] += 1
        if signed >= 0:
            day_map[key]["income"] += signed
        else:
            day_map[key]["expense"] += -signed

    rows = [tx for tx in transactions_for_month(session, user_id, month) if tx["source"] == "recurrence"]
    for tx in rows:
        add_event(
            tx["date"],
            tx["comment"] or tx["category"],
            tx["amount"],
            tx["type"],
            tx["category"],
            tx["account"],
            "Recurrence ajoutee",
        )

    existing_recurrences = {
        (tx["recurring_id"], tx["recurring_month"])
        for tx in rows
        if tx["source"] == "recurrence" and tx["recurring_id"] and tx["recurring_month"]
    }
    templates = session.execute(
        owned(select(RecurringTemplate).order_by(RecurringTemplate.day, RecurringTemplate.name), RecurringTemplate, user_id)
    ).scalars().all()
    for template in templates:
        if not template.active:
            continue
        start = template.start_month or "0000-00"
        end = template.end_month or "9999-12"
        if month < start or month > end or (template.id, month) in existing_recurrences:
            continue
        event_day = min(int(template.day), days_count)
        event_date = date(year, month_number, event_day)
        add_event(
            event_date,
            template.name,
            signed_amount(template.amount, template.tx_type),
            template.tx_type,
            template.category,
            template.account,
            "Modele recurrent",
        )

    recurrence_income = sum(day["income"] for day in days)
    recurrence_expense = sum(day["expense"] for day in days)
    for key in events_by_day:
        events_by_day[key] = sorted(events_by_day[key], key=lambda item: (item["source"], item["label"]))
    for day in days:
        if not day["events_count"]:
            continue
        if day["date"] > today:
            day["tone"] = "upcoming"
        elif day["income"] >= day["expense"]:
            day["tone"] = "positive"
        else:
            day["tone"] = "negative"

    return {
        "month": month,
        "months": DASHBOARD_MONTHS,
        "days": days,
        "events_by_day": events_by_day,
        "totals": {
            "revenus": recurrence_income,
            "depenses": recurrence_expense,
            "cashflow": recurrence_income - recurrence_expense,
            "savings_rate": (recurrence_income - recurrence_expense) / recurrence_income if recurrence_income else 0,
        },
    }


def budget_rows(session, user_id, month):
    rows = transactions_for_month(session, user_id, month)
    expenses = category_expenses(rows)
    budgets = budget_lookup(session, user_id, month)
    expense_categories = categories(session, user_id, "Depense")

    result = []
    for category in expense_categories:
        planned = budgets.get(category.name, 0)
        actual = expenses.get(category.name, 0)
        variance = planned - actual
        over_pct = (actual / planned - 1) if planned else (1 if actual else 0)
        if over_pct > 0.2:
            alert = "Alerte >20%"
        elif over_pct > 0:
            alert = "A surveiller"
        else:
            alert = "OK"
        result.append(
            {
                "category": category.name,
                "category_id": category.id,
                "planned": planned,
                "actual": actual,
                "variance": variance,
                "over_pct": over_pct,
                "alert": alert,
            }
        )
    return result


def income_budget_rows(session, user_id, month):
    rows = transactions_for_month(session, user_id, month)
    actuals = category_income(rows)
    budgets = income_budget_lookup(session, user_id, month)
    income_categories = categories(session, user_id, "Revenu")

    result = []
    for category in income_categories:
        planned = budgets.get(category.name, 0)
        actual = actuals.get(category.name, 0)
        result.append(
            {
                "category": category.name,
                "category_id": category.id,
                "planned": planned,
                "actual": actual,
                "variance": actual - planned,
                "over_pct": (actual / planned - 1) if planned else (1 if actual else 0),
            }
        )
    return result


def scores(session, user_id, month):
    rows = transactions_for_month(session, user_id, month)
    totals = month_totals(rows)
    budget = budget_rows(session, user_id, month)
    hard_alerts = sum(1 for row in budget if row["alert"] == "Alerte >20%")
    soft_alerts = sum(1 for row in budget if row["alert"] == "A surveiller")
    discipline = max(0, 100 - hard_alerts * 15 - soft_alerts * 5)
    saving = min(100, max(0, totals["savings_rate"] * 400))
    cashflow = 100 if totals["cashflow"] >= 0 else 40
    return {
        "discipline": round(discipline),
        "saving": round(saving),
        "cashflow": round(cashflow),
        "global": round((discipline + saving + cashflow) / 3),
    }


def alerts(session, user_id, month):
    rows = transactions_for_month(session, user_id, month)
    totals = month_totals(rows)
    budget = budget_rows(session, user_id, month)
    fastfood = next((row for row in budget if row["category"] == "Fastfood/restau"), None)
    return [
        {"label": "Depassement budget >20%", "state": "ALERTE" if any(row["alert"] == "Alerte >20%" for row in budget) else "OK"},
        {"label": "Fastfood/restau > budget", "state": "ALERTE" if fastfood and fastfood["actual"] > fastfood["planned"] else "OK"},
        {"label": "Cashflow negatif", "state": "ALERTE" if totals["cashflow"] < 0 else "OK"},
        {"label": "Aucun revenu saisi", "state": "ALERTE" if totals["revenus"] == 0 else "OK"},
    ]


def monthly_series(session, user_id):
    rows = all_transactions(session, user_id)
    series = []
    for month in DASHBOARD_MONTHS:
        month_rows = [tx for tx in rows if tx["month"] == month]
        totals = month_totals(month_rows)
        series.append({"month": month, **totals})
    return series


def planned_income_for_month(session, user_id, month):
    return sum(
        row.planned or 0
        for row in session.execute(
            owned(select(IncomeBudget).where(IncomeBudget.month == month), IncomeBudget, user_id)
        ).scalars()
    )


def planned_expenses_for_month(session, user_id, month):
    return sum(
        row.planned or 0
        for row in session.execute(
            owned(select(MonthlyBudget).where(MonthlyBudget.month == month), MonthlyBudget, user_id)
        ).scalars()
    )


def dashboard_month(session, user_id, month):
    all_rows = all_transactions(session, user_id)
    rows = [tx for tx in all_rows if tx["month"] == month]
    balance_rows = [tx for tx in all_rows if tx["month"] <= month]
    account_names = accounts(session, user_id)
    expense_by_category = category_expenses(rows)
    budget = budget_rows(session, user_id, month)
    totals = month_totals(rows)
    planned_actual = {
        "income_planned": planned_income_for_month(session, user_id, month),
        "income_actual": totals["revenus"],
        "outcome_planned": planned_expenses_for_month(session, user_id, month),
        "outcome_actual": totals["depenses"],
    }
    return {
        "month": month,
        "months": DASHBOARD_MONTHS,
        "totals": totals,
        "planned_actual": planned_actual,
        "scores": scores(session, user_id, month),
        "alerts": alerts(session, user_id, month),
        "category_expenses": expense_by_category,
        "category_income": category_income(rows),
        "accounts": account_summary(rows, account_names, balance_rows=balance_rows),
        "budget": budget,
        "transactions": sorted(rows, key=lambda item: item["date"], reverse=True),
        "series": monthly_series(session, user_id),
    }


def dashboard_total(session, user_id):
    rows = all_transactions(session, user_id)
    account_names = accounts(session, user_id)
    account_totals = account_summary(rows, account_names)
    planned_actual_rows = planned_vs_actual(session, user_id)
    totals = month_totals(rows)
    planned_actual = {
        "income_planned": sum(row["income_planned"] for row in planned_actual_rows),
        "income_actual": sum(row["income_actual"] for row in planned_actual_rows),
        "outcome_planned": sum(row["outcome_planned"] for row in planned_actual_rows),
        "outcome_actual": sum(row["outcome_actual"] for row in planned_actual_rows),
    }
    return {
        "totals": totals,
        "category_expenses": category_expenses(rows),
        "category_expenses_by_month": category_expenses_by_month(rows),
        "category_income": category_income(rows),
        "accounts": account_totals,
        "series": monthly_series(session, user_id),
        "planned_actual": planned_actual,
        "planned_actual_rows": planned_actual_rows,
        "transactions_count": len(rows),
    }


def planned_vs_actual(session, user_id):
    rows = all_transactions(session, user_id)
    result = []
    for month in DASHBOARD_MONTHS:
        month_rows = [tx for tx in rows if tx["month"] == month]
        totals = month_totals(month_rows)
        planned_income = planned_income_for_month(session, user_id, month)
        planned_outcome = planned_expenses_for_month(session, user_id, month)
        result.append(
            {
                "month": month,
                "income_planned": planned_income,
                "income_actual": totals["revenus"],
                "outcome_planned": planned_outcome,
                "outcome_actual": totals["depenses"],
                "income_gap": totals["revenus"] - planned_income,
                "outcome_gap": planned_outcome - totals["depenses"],
            }
        )
    return result
