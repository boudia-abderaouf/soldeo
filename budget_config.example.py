from datetime import date
from pathlib import Path


OUTPUT_FILE = Path("Budget_personnel.xlsx")
TRANSACTION_CAPACITY = 2500
PARAMETER_CAPACITY = 200

EXPENSE_CATEGORIES = [
    "Alimentation",
    "Logement",
    "Transports",
    "Sante",
    "Loisirs",
    "Restaurants",
    "Voyage",
    "Autres",
]

INCOME_CATEGORIES = [
    "Salaire",
    "CAF",
    "Bonus",
    "Remboursement",
    "Autres",
]

ACCOUNTS = ["Compte courant", "Epargne", "Cash"]
TYPES = ["Depense", "Revenu"]
DEBT_STATUS = ["Ouverte", "Remboursee", "Annulee"]
DEBT_DIRECTIONS = ["A recevoir", "A payer"]

DEFAULT_BUDGETS = {
    "Alimentation": 250,
    "Logement": 800,
    "Transports": 100,
    "Sante": 50,
    "Loisirs": 100,
    "Restaurants": 80,
    "Voyage": 100,
    "Autres": 100,
}

BUDGET_MONTHS = [f"2026-{month:02d}" for month in range(1, 13)]
FORECAST_MONTHS = BUDGET_MONTHS[:]
HOUSE_MONTHS = []
DASHBOARD_MONTHS = BUDGET_MONTHS[:]

RECURRING_TEMPLATES = [
    # ("Oui", "Loyer", 1, 800.00, "Depense", "Logement", "Compte courant", "Loyer", "2026-01", "2026-12"),
]

INITIAL_TRANSACTIONS = [
    (date(2026, 1, 1), 2500.00, "Revenu", "Salaire", "Compte courant", "Salaire"),
    (date(2026, 1, 2), -45.00, "Depense", "Alimentation", "Compte courant", "Courses"),
]
