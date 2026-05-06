from datetime import date
from pathlib import Path


OUTPUT_FILE = Path("Budget_personnel.xlsx")
TRANSACTION_CAPACITY = 2500
PARAMETER_CAPACITY = 200

EXPENSE_CATEGORIES = [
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

INCOME_CATEGORIES = [
    "Salaire",
    "Remboursement recu",
    "Argent emprunte",
]

ACCOUNTS = ["Compte courant", "Epargne", "Cash"]
TYPES = ["Depense", "Revenu"]
DEBT_STATUS = ["Ouverte", "Remboursee", "Annulee"]
DEBT_DIRECTIONS = ["A recevoir", "A payer"]

DEFAULT_BUDGETS = {
    "Alimentation": 250,
    "Cadeaux": 60,
    "Electricité": 90,
    "Restaurant": 120,
    "Habitation": 800,
    "Investissement": 100,
    "Pret accorde": 0,
    "Remboursement paye": 0,
    "Transports": 90,
    "Voyage": 100,
}

BUDGET_MONTHS = [f"2026-{month:02d}" for month in range(1, 13)]
FORECAST_MONTHS = BUDGET_MONTHS[:]
HOUSE_MONTHS = []
DASHBOARD_MONTHS = BUDGET_MONTHS[:]

RECURRING_TEMPLATES = [
    # ("Oui", "Loyer", 1, 800.00, "Depense", "Habitation", "Compte courant", "Loyer", "2026-01", "2026-12"),
]

INITIAL_TRANSACTIONS = [
    (date(2026, 1, 1), 2500.00, "Revenu", "Salaire", "Compte courant", "Salaire"),
    (date(2026, 1, 2), -45.00, "Depense", "Alimentation", "Compte courant", "Courses"),
]
