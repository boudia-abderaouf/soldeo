import sys
from io import BytesIO
from uuid import uuid4
from calendar import monthrange
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flask import Flask, flash, g, redirect, render_template, request, send_file, session as browser_session, url_for  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402
from werkzeug.security import check_password_hash, generate_password_hash  # noqa: E402

from budget_config import BUDGET_MONTHS  # noqa: E402
from webapp.db import (  # noqa: E402
    Account,
    Category,
    IncomeBudget,
    MonthlyBudget,
    RecurringTemplate,
    SavingsGoal,
    Transaction,
    User,
    session_scope,
)
from webapp.logic import (  # noqa: E402
    accounts as account_rows,
    all_transactions,
    budget_rows,
    calendar_month,
    categories as category_rows,
    current_month,
    dashboard_month,
    dashboard_total,
    income_budget_rows,
    planned_vs_actual,
    project_tag_for,
    signed_amount,
)
from webapp.seed import assign_legacy_rows, seed_database, seed_demo_data  # noqa: E402


app = Flask(__name__)
app.secret_key = "budget-local-dev"
seed_database(reset=False)

PUBLIC_ENDPOINTS = {"home", "login", "register", "static"}
BILLING_ENDPOINTS = {"billing", "activate_subscription", "logout", "static"}
SUBSCRIPTION_PLANS = {
    "monthly": {"label": "Mensuel", "price": "1 EUR / mois", "months": 1},
    "yearly": {"label": "Annuel", "price": "10 EUR / an", "months": 12},
}
GOAL_STATUSES = {"Actif", "Pause", "Termine"}
PASSWORD_MIN_LENGTH = 10
COMMON_PASSWORDS = {
    "password",
    "password123",
    "azerty123",
    "qwerty123",
    "motdepasse",
    "soldeo123",
}


@app.template_filter("eur")
def eur(value):
    return f"{float(value or 0):,.2f} EUR".replace(",", " ")


@app.template_filter("pct")
def pct(value):
    return f"{float(value or 0) * 100:.1f}%"


@app.template_filter("datefr")
def datefr(value):
    if not value:
        return ""
    return value.strftime("%d/%m/%Y")


def pdf_eur(value):
    return f"{float(value or 0):,.2f} EUR".replace(",", " ")


def build_monthly_pdf(data):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()

    def styled_table(rows, widths=None):
        table = Table(rows, colWidths=widths)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172033")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dde3ec")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f7fb")]),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        return table

    top_categories = list(data["category_expenses"].items())[:8] or [("Aucune depense", 0)]
    account_rows = data["accounts"] or []
    story = [
        Paragraph(f"Soldeo - Resume mensuel {data['month']}", styles["Title"]),
        Spacer(1, 12),
        styled_table(
            [
                ["Indicateur", "Montant"],
                ["Revenus", pdf_eur(data["totals"]["revenus"])],
                ["Depenses", pdf_eur(data["totals"]["depenses"])],
                ["Solde du mois", pdf_eur(data["totals"]["cashflow"])],
                ["Taux epargne", pct(data["totals"]["savings_rate"])],
            ],
            [260, 220],
        ),
        Spacer(1, 18),
        Paragraph("Prevu / reel", styles["Heading2"]),
        styled_table(
            [
                ["Flux", "Prevu", "Reel", "Ecart"],
                [
                    "Revenus",
                    pdf_eur(data["planned_actual"]["income_planned"]),
                    pdf_eur(data["planned_actual"]["income_actual"]),
                    pdf_eur(data["planned_actual"]["income_actual"] - data["planned_actual"]["income_planned"]),
                ],
                [
                    "Sorties",
                    pdf_eur(data["planned_actual"]["outcome_planned"]),
                    pdf_eur(data["planned_actual"]["outcome_actual"]),
                    pdf_eur(data["planned_actual"]["outcome_planned"] - data["planned_actual"]["outcome_actual"]),
                ],
            ],
            [150, 110, 110, 110],
        ),
        Spacer(1, 18),
        Paragraph("Top categories de depenses", styles["Heading2"]),
        styled_table([["Categorie", "Montant"]] + [[category, pdf_eur(amount)] for category, amount in top_categories], [320, 160]),
        Spacer(1, 18),
        Paragraph("Comptes du mois", styles["Heading2"]),
        styled_table(
            [["Compte", "Entrees", "Sorties", "Net"]]
            + [[row["account"], pdf_eur(row["income"]), pdf_eur(row["expense"]), pdf_eur(row["net"])] for row in account_rows],
            [170, 100, 100, 110],
        ),
    ]
    doc.build(story)
    buffer.seek(0)
    return buffer


def parse_date(value):
    return datetime.strptime(value, "%Y-%m-%d").date()


def parse_birth_date(value):
    raw = (value or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def parse_optional_date(value):
    raw = (value or "").strip()
    return parse_date(raw) if raw else None


def form_float(name, default=0):
    raw = (request.form.get(name) or "").replace(",", ".")
    return float(raw) if raw else default


def form_int(name, default=0):
    raw = request.form.get(name) or ""
    return int(raw) if raw else default


def normalize_month(value):
    raw = (value or "").strip()
    if not raw:
        return ""
    if len(raw) >= 7:
        return raw[:7]
    return raw


def add_calendar_months(value, months):
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)


def ensure_subscription(user):
    today = date.today()
    if not user.created_at:
        user.created_at = today
    if not user.trial_ends_at:
        user.trial_ends_at = user.created_at + timedelta(days=30)
    if not user.subscription_status:
        user.subscription_status = "trial"
    if user.subscription_ends_at and user.subscription_ends_at >= today:
        user.subscription_status = "active"
    elif user.trial_ends_at and user.trial_ends_at >= today and user.subscription_status != "active":
        user.subscription_status = "trial"
    elif not user.subscription_ends_at or user.subscription_ends_at < today:
        user.subscription_status = "expired"


def subscription_state(user):
    if not user:
        return {"status": "anonymous", "can_access": False}
    today = date.today()
    trial_active = bool(user.trial_ends_at and user.trial_ends_at >= today)
    paid_active = bool(user.subscription_ends_at and user.subscription_ends_at >= today)
    if paid_active:
        status = "active"
        ends_at = user.subscription_ends_at
        label = "Abonnement actif"
    elif trial_active:
        status = "trial"
        ends_at = user.trial_ends_at
        label = "Essai gratuit"
    else:
        status = "expired"
        ends_at = user.subscription_ends_at or user.trial_ends_at
        label = "Acces expire"
    days_left = max(0, (ends_at - today).days) if ends_at else 0
    return {
        "status": status,
        "label": label,
        "plan": user.subscription_plan or "",
        "can_access": status in {"trial", "active"},
        "created_at": user.created_at,
        "trial_ends_at": user.trial_ends_at,
        "subscription_ends_at": user.subscription_ends_at,
        "ends_at": ends_at,
        "days_left": days_left,
    }


def password_errors(password, email=""):
    email_prefix = (email or "").split("@")[0].lower()
    password_lower = (password or "").lower()
    errors = []
    if len(password or "") < PASSWORD_MIN_LENGTH:
        errors.append(f"Le mot de passe doit contenir au moins {PASSWORD_MIN_LENGTH} caracteres.")
    if not any(char.islower() for char in password or ""):
        errors.append("Ajoute au moins une lettre minuscule.")
    if not any(char.isupper() for char in password or ""):
        errors.append("Ajoute au moins une lettre majuscule.")
    if not any(char.isdigit() for char in password or ""):
        errors.append("Ajoute au moins un chiffre.")
    if not any(not char.isalnum() for char in password or ""):
        errors.append("Ajoute au moins un caractere special.")
    if password_lower in COMMON_PASSWORDS:
        errors.append("Ce mot de passe est trop courant.")
    if email_prefix and len(email_prefix) >= 4 and email_prefix in password_lower:
        errors.append("Le mot de passe ne doit pas contenir ton email.")
    return errors


def validate_password_form(password, confirmation, email=""):
    errors = []
    if password != confirmation:
        errors.append("La confirmation du mot de passe ne correspond pas.")
    errors.extend(password_errors(password, email=email))
    return errors


def current_user_id():
    return int(browser_session["user_id"])


@app.before_request
def load_logged_user():
    g.user = None
    user_id = browser_session.get("user_id")
    if user_id:
        with session_scope() as db:
            user = db.get(User, int(user_id))
            if user:
                ensure_subscription(user)
            g.user = user
        if not g.user:
            browser_session.clear()

    if request.endpoint in PUBLIC_ENDPOINTS or request.endpoint is None:
        return None
    if not g.user:
        return redirect(url_for("login", next=request.full_path))
    if request.endpoint not in BILLING_ENDPOINTS and not subscription_state(g.user)["can_access"]:
        flash("Ton essai gratuit est termine. Choisis un plan pour recuperer l'acces a tes donnees.")
        return redirect(url_for("billing"))
    return None


def load_form_lists(session, user_id):
    return {
        "expense_categories": category_rows(session, user_id, "Depense"),
        "income_categories": category_rows(session, user_id, "Revenu"),
        "accounts": account_rows(session, user_id),
    }


@app.context_processor
def inject_quick_add_lists():
    user = getattr(g, "user", None)
    if not user:
        return {
            "current_user": None,
            "expense_categories": [],
            "income_categories": [],
            "accounts": [],
        }
    with session_scope() as db:
        lists = load_form_lists(db, user.id)
    lists["current_user"] = user
    lists["subscription"] = subscription_state(user)
    return lists


def create_transaction_from_form(session, user_id, source="manuel"):
    tx_type = request.form.get("tx_type") or "Depense"
    category = request.form.get("category") or ""
    tx = Transaction(
        user_id=user_id,
        tx_date=parse_date(request.form["tx_date"]),
        amount=signed_amount(form_float("amount"), tx_type),
        tx_type=tx_type,
        category=category,
        account=request.form.get("account") or "",
        comment=request.form.get("comment") or "",
        is_debt=request.form.get("is_debt") == "on",
        debt_direction=request.form.get("debt_direction") or "",
        project_tag=request.form.get("project_tag") or project_tag_for(category),
        source=source,
    )
    session.add(tx)
    return tx


def update_transaction_from_form(tx):
    tx_type = request.form.get("tx_type") or "Depense"
    category = request.form.get("category") or ""
    tx.tx_date = parse_date(request.form["tx_date"])
    tx.amount = signed_amount(form_float("amount"), tx_type)
    tx.tx_type = tx_type
    tx.category = category
    tx.account = request.form.get("account") or ""
    tx.comment = request.form.get("comment") or ""
    tx.is_debt = request.form.get("is_debt") == "on"
    tx.debt_direction = request.form.get("debt_direction") or ""
    tx.project_tag = request.form.get("project_tag") or project_tag_for(category)


def update_recurrence_from_form(recurrence):
    tx_type = request.form.get("tx_type") or "Depense"
    category = request.form.get("category") or ""
    recurrence.active = request.form.get("active") == "on"
    recurrence.name = request.form.get("name") or category
    recurrence.day = form_int("day", 1)
    recurrence.amount = abs(form_float("amount"))
    recurrence.tx_type = tx_type
    recurrence.category = category
    recurrence.account = request.form.get("account") or ""
    recurrence.comment = request.form.get("comment") or ""
    recurrence.start_month = normalize_month(request.form.get("start_month")) or current_month()
    recurrence.end_month = normalize_month(request.form.get("end_month"))
    recurrence.project_tag = project_tag_for(category)


def months_until(target_date):
    if not target_date:
        return 0
    today = date.today()
    if target_date <= today:
        return 0
    months = (target_date.year - today.year) * 12 + target_date.month - today.month
    return max(1, months)


def savings_goal_to_dict(goal):
    target = float(goal.target_amount or 0)
    current = float(goal.current_amount or 0)
    remaining = max(target - current, 0)
    months = months_until(goal.target_date)
    return {
        "id": goal.id,
        "name": goal.name,
        "target_amount": target,
        "current_amount": current,
        "target_date": goal.target_date,
        "category": goal.category or "",
        "status": goal.status or "Actif",
        "remaining": remaining,
        "progress_pct": min(100, max(0, current / target * 100)) if target else 0,
        "monthly_needed": remaining / months if months else remaining,
        "months_left": months,
    }


def update_savings_goal_from_form(goal):
    status = request.form.get("status") or "Actif"
    if status not in GOAL_STATUSES:
        status = "Actif"
    goal.name = (request.form.get("name") or "").strip()
    goal.target_amount = max(0, form_float("target_amount"))
    goal.current_amount = max(0, form_float("current_amount"))
    goal.target_date = parse_optional_date(request.form.get("target_date"))
    goal.category = (request.form.get("category") or "").strip()
    goal.status = status


def create_transaction_from_recurrence(session, user_id, recurrence, target_month):
    month = normalize_month(target_month) or current_month()
    existing = session.execute(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.source == "recurrence",
            Transaction.recurring_id == recurrence.id,
            Transaction.recurring_month == month,
        )
    ).scalar_one_or_none()
    if existing:
        return False

    year, month_number = [int(part) for part in month.split("-")]
    day = min(int(recurrence.day), monthrange(year, month_number)[1])
    session.add(
        Transaction(
            user_id=user_id,
            tx_date=date(year, month_number, day),
            amount=signed_amount(recurrence.amount, recurrence.tx_type),
            tx_type=recurrence.tx_type,
            category=recurrence.category,
            account=recurrence.account,
            comment=recurrence.comment or recurrence.name,
            is_debt=bool(recurrence.is_debt),
            debt_direction=recurrence.debt_direction or "",
            project_tag=recurrence.project_tag or project_tag_for(recurrence.category),
            source="recurrence",
            recurring_id=recurrence.id,
            recurring_month=month,
        )
    )
    return True


def upsert_expense_budget(session, user_id, month, category, planned):
    row = session.execute(
        select(MonthlyBudget).where(
            MonthlyBudget.user_id == user_id,
            MonthlyBudget.month == month,
            MonthlyBudget.category == category,
        )
    ).scalar_one_or_none()
    if row:
        row.planned = planned
    else:
        session.add(MonthlyBudget(user_id=user_id, month=month, category=category, planned=planned))


def upsert_income_budget(session, user_id, month, category, planned):
    row = session.execute(
        select(IncomeBudget).where(
            IncomeBudget.user_id == user_id,
            IncomeBudget.month == month,
            IncomeBudget.category == category,
        )
    ).scalar_one_or_none()
    if row:
        row.planned = planned
    else:
        session.add(IncomeBudget(user_id=user_id, month=month, category=category, planned=planned))


@app.route("/")
def home():
    return render_template("landing.html")


@app.route("/connexion", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        with session_scope() as db:
            user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user and check_password_hash(user.password_hash, password):
            browser_session.clear()
            browser_session["user_id"] = user.id
            flash("Connexion reussie.")
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Identifiants incorrects.")
    return render_template("login.html")


@app.route("/inscription", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        password_confirmation = request.form.get("password_confirmation") or ""
        if not email or not password:
            flash("Email et mot de passe obligatoires.")
            return render_template("register.html")
        errors = validate_password_form(password, password_confirmation, email=email)
        if errors:
            for error in errors:
                flash(error)
            return render_template("register.html")
        try:
            with session_scope() as db:
                first_user = db.query(User).count() == 0
                user = User(
                    email=email,
                    password_hash=generate_password_hash(password),
                    birth_date=parse_birth_date(request.form.get("birth_date")),
                    gender=request.form.get("gender") or "",
                    phone=request.form.get("phone") or "",
                    created_at=date.today(),
                    trial_ends_at=date.today() + timedelta(days=30),
                    subscription_status="trial",
                )
                db.add(user)
                db.flush()
                if first_user:
                    assign_legacy_rows(db, user.id, include_placeholder_id=True)
                browser_session["user_id"] = user.id
            flash("Compte cree.")
            return redirect(url_for("onboarding"))
        except IntegrityError:
            flash("Cet email existe deja.")
    return render_template("register.html")


@app.route("/securite", methods=["GET", "POST"])
def security():
    if request.method == "POST":
        current_password = request.form.get("current_password") or ""
        new_password = request.form.get("new_password") or ""
        password_confirmation = request.form.get("password_confirmation") or ""
        with session_scope() as db:
            user = db.get(User, current_user_id())
            if not user or not check_password_hash(user.password_hash, current_password):
                flash("Mot de passe actuel incorrect.")
                return redirect(url_for("security"))
            errors = validate_password_form(new_password, password_confirmation, email=user.email)
            if check_password_hash(user.password_hash, new_password):
                errors.append("Le nouveau mot de passe doit etre different de l'ancien.")
            if errors:
                for error in errors:
                    flash(error)
                return redirect(url_for("security"))
            user.password_hash = generate_password_hash(new_password)
            flash("Mot de passe mis a jour.")
    return render_template("security.html", min_length=PASSWORD_MIN_LENGTH)


@app.route("/onboarding")
def onboarding():
    with session_scope() as db:
        form_lists = load_form_lists(db, current_user_id())
    return render_template("onboarding.html", **form_lists)


@app.post("/onboarding/accounts")
def onboarding_accounts():
    user_id = current_user_id()
    name = (request.form.get("name") or "").strip()
    if not name:
        flash("Nom de compte obligatoire.")
        return redirect(url_for("onboarding"))

    with session_scope() as db:
        exists = db.execute(select(Account).where(Account.user_id == user_id, Account.name == name)).scalar_one_or_none()
        if exists:
            flash("Ce compte existe deja.")
        else:
            db.add(Account(user_id=user_id, name=name, initial_balance=form_float("initial_balance")))
            flash("Compte ajoute.")
    return redirect(url_for("onboarding"))


@app.post("/onboarding/categories")
def onboarding_categories():
    user_id = current_user_id()
    name = (request.form.get("name") or "").strip()
    kind = request.form.get("kind") or "Depense"
    if not name:
        flash("Nom de categorie obligatoire.")
        return redirect(url_for("onboarding"))

    with session_scope() as db:
        exists = db.execute(
            select(Category).where(Category.user_id == user_id, Category.name == name, Category.kind == kind)
        ).scalar_one_or_none()
        if exists:
            flash("Cette categorie existe deja.")
        else:
            db.add(Category(user_id=user_id, name=name, kind=kind))
            flash("Categorie ajoutee.")
    return redirect(url_for("onboarding"))


@app.post("/onboarding/demo-data")
def onboarding_demo_data():
    with session_scope() as db:
        seed_demo_data(db, current_user_id())
    flash("Donnees exemple chargees.")
    return redirect(url_for("onboarding"))


@app.post("/deconnexion")
def logout():
    browser_session.clear()
    flash("Deconnexion effectuee.")
    return redirect(url_for("home"))


@app.route("/abonnement")
def billing():
    return render_template("billing.html", state=subscription_state(g.user), plans=SUBSCRIPTION_PLANS)


@app.post("/abonnement/payer")
def activate_subscription():
    plan_key = request.form.get("plan") or ""
    plan = SUBSCRIPTION_PLANS.get(plan_key)
    if not plan:
        flash("Plan invalide.")
        return redirect(url_for("billing"))

    today = date.today()
    with session_scope() as db:
        user = db.get(User, current_user_id())
        ensure_subscription(user)
        start_date = user.subscription_ends_at if user.subscription_ends_at and user.subscription_ends_at > today else today
        user.subscription_plan = plan_key
        user.subscription_status = "active"
        user.last_payment_at = today
        user.subscription_ends_at = add_calendar_months(start_date, plan["months"])
    flash("Paiement valide. Tes donnees sont de nouveau accessibles.")
    return redirect(url_for("dashboard"))


@app.route("/dashboard")
def dashboard():
    month = request.args.get("month") or current_month()
    with session_scope() as db:
        data = dashboard_month(db, current_user_id(), month)
    return render_template("dashboard_month.html", data=data)


@app.route("/dashboard/export-pdf")
def dashboard_export_pdf():
    month = normalize_month(request.args.get("month")) or current_month()
    with session_scope() as db:
        data = dashboard_month(db, current_user_id(), month)
    try:
        pdf_file = build_monthly_pdf(data)
    except ImportError:
        flash("Installe reportlab avec pip install -r requirements-webapp.txt pour exporter en PDF.")
        return redirect(url_for("dashboard", month=month))
    return send_file(
        pdf_file,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"soldeo-{month}.pdf",
    )


@app.route("/dashboard-total")
def dashboard_total_view():
    with session_scope() as db:
        data = dashboard_total(db, current_user_id())
    return render_template("dashboard_total.html", data=data)


@app.route("/calendrier")
def calendrier():
    month = normalize_month(request.args.get("month")) or current_month()
    with session_scope() as db:
        data = calendar_month(db, current_user_id(), month)
    return render_template("calendar.html", data=data)


@app.post("/quick-transaction")
def quick_transaction():
    with session_scope() as db:
        create_transaction_from_form(db, current_user_id())
    flash("Transaction ajoutee.")
    return redirect(request.referrer or url_for("transactions"))


@app.post("/transfers")
def create_transfer():
    user_id = current_user_id()
    source = request.form.get("source_account") or ""
    destination = request.form.get("destination_account") or ""
    amount = abs(form_float("amount"))
    tx_date = parse_date(request.form["tx_date"])
    comment = request.form.get("comment") or "Virement interne"

    with session_scope() as db:
        allowed_accounts = {account.name for account in account_rows(db, user_id)}
        if (
            not source
            or not destination
            or source == destination
            or amount <= 0
            or source not in allowed_accounts
            or destination not in allowed_accounts
        ):
            flash("Virement invalide.")
            return redirect(request.referrer or url_for("comptes"))

        group = uuid4().hex
        db.add(
            Transaction(
                user_id=user_id,
                tx_date=tx_date,
                amount=-amount,
                tx_type="Virement",
                category="Virement interne",
                account=source,
                comment=comment,
                source="virement",
                transfer_group=group,
                transfer_account=destination,
            )
        )
        db.add(
            Transaction(
                user_id=user_id,
                tx_date=tx_date,
                amount=amount,
                tx_type="Virement",
                category="Virement interne",
                account=destination,
                comment=comment,
                source="virement",
                transfer_group=group,
                transfer_account=source,
            )
        )
    flash("Virement ajoute.")
    return redirect(request.referrer or url_for("comptes"))


@app.route("/transactions", methods=["GET", "POST"])
def transactions():
    user_id = current_user_id()
    if request.method == "POST":
        with session_scope() as db:
            create_transaction_from_form(db, user_id)
        flash("Transaction ajoutee.")
        return redirect(url_for("transactions", month=request.args.get("month", "")))

    month = request.args.get("month") or ""
    with session_scope() as db:
        rows = all_transactions(db, user_id)
        if month:
            rows = [row for row in rows if row["month"] == month]
        rows = sorted(rows, key=lambda item: item["date"], reverse=True)
        form_lists = load_form_lists(db, user_id)
    return render_template(
        "transactions.html",
        rows=rows,
        month=month,
        months=BUDGET_MONTHS,
        **form_lists,
    )


@app.route("/transactions/<int:tx_id>/edit", methods=["GET", "POST"])
def edit_transaction(tx_id):
    user_id = current_user_id()
    with session_scope() as db:
        tx = db.execute(select(Transaction).where(Transaction.id == tx_id, Transaction.user_id == user_id)).scalar_one_or_none()
        if not tx:
            flash("Transaction introuvable.")
            return redirect(url_for("transactions"))
        if request.method == "POST":
            update_transaction_from_form(tx)
            flash("Transaction modifiee.")
            return redirect(url_for("transactions"))
        form_lists = load_form_lists(db, user_id)
        tx_data = tx
    return render_template("transaction_edit.html", tx=tx_data, **form_lists)


@app.post("/transactions/<int:tx_id>/delete")
def delete_transaction(tx_id):
    user_id = current_user_id()
    with session_scope() as db:
        tx = db.execute(select(Transaction).where(Transaction.id == tx_id, Transaction.user_id == user_id)).scalar_one_or_none()
        if tx:
            if tx.transfer_group:
                linked_rows = db.execute(
                    select(Transaction).where(Transaction.user_id == user_id, Transaction.transfer_group == tx.transfer_group)
                ).scalars().all()
                for row in linked_rows:
                    db.delete(row)
                flash("Virement supprime.")
            else:
                db.delete(tx)
                flash("Transaction supprimee.")
    return redirect(url_for("transactions"))


@app.route("/recurrences", methods=["GET", "POST"])
def recurrences():
    user_id = current_user_id()
    if request.method == "POST":
        with session_scope() as db:
            recurrence = RecurringTemplate(user_id=user_id)
            update_recurrence_from_form(recurrence)
            db.add(recurrence)
        flash("Recurrence ajoutee.")
        return redirect(url_for("recurrences"))

    with session_scope() as db:
        templates = db.execute(
            select(RecurringTemplate).where(RecurringTemplate.user_id == user_id).order_by(RecurringTemplate.id)
        ).scalars().all()
        synced = [row for row in all_transactions(db, user_id) if row["source"] == "recurrence"]
        form_lists = load_form_lists(db, user_id)
    return render_template(
        "recurrences.html",
        templates=templates,
        synced=sorted(synced, key=lambda item: item["date"], reverse=True)[:80],
        current_month=current_month(),
        **form_lists,
    )


@app.route("/recurrences/<int:recurring_id>/edit", methods=["GET", "POST"])
def edit_recurrence(recurring_id):
    user_id = current_user_id()
    with session_scope() as db:
        recurrence = db.execute(
            select(RecurringTemplate).where(RecurringTemplate.id == recurring_id, RecurringTemplate.user_id == user_id)
        ).scalar_one_or_none()
        if not recurrence:
            flash("Recurrence introuvable.")
            return redirect(url_for("recurrences"))
        if request.method == "POST":
            update_recurrence_from_form(recurrence)
            flash("Recurrence modifiee.")
            return redirect(url_for("recurrences"))
        form_lists = load_form_lists(db, user_id)
        data = recurrence
    return render_template("recurrence_edit.html", recurrence=data, **form_lists)


@app.post("/recurrences/<int:recurring_id>/toggle")
def toggle_recurrence(recurring_id):
    user_id = current_user_id()
    with session_scope() as db:
        recurrence = db.execute(
            select(RecurringTemplate).where(RecurringTemplate.id == recurring_id, RecurringTemplate.user_id == user_id)
        ).scalar_one_or_none()
        if recurrence:
            recurrence.active = not recurrence.active
            flash("Recurrence mise a jour.")
    return redirect(url_for("recurrences"))


@app.post("/recurrences/<int:recurring_id>/add-month")
def add_recurrence_month(recurring_id):
    user_id = current_user_id()
    target_month = normalize_month(request.form.get("target_month")) or current_month()
    with session_scope() as db:
        recurrence = db.execute(
            select(RecurringTemplate).where(RecurringTemplate.id == recurring_id, RecurringTemplate.user_id == user_id)
        ).scalar_one_or_none()
        if not recurrence:
            flash("Modele recurrent introuvable.")
            return redirect(url_for("recurrences"))
        created = create_transaction_from_recurrence(db, user_id, recurrence, target_month)
        flash("Ajoute dans Transactions." if created else "Deja ajoute pour ce mois.")
    return redirect(url_for("recurrences"))


@app.post("/recurrences/<int:recurring_id>/delete")
def delete_recurrence(recurring_id):
    user_id = current_user_id()
    with session_scope() as db:
        recurrence = db.execute(
            select(RecurringTemplate).where(RecurringTemplate.id == recurring_id, RecurringTemplate.user_id == user_id)
        ).scalar_one_or_none()
        if recurrence:
            db.delete(recurrence)
            flash("Modele recurrent supprime. Les transactions deja ajoutees restent conservees.")
    return redirect(url_for("recurrences"))


@app.route("/budgets", methods=["GET", "POST"])
def budgets():
    user_id = current_user_id()
    month = request.values.get("month") or current_month()
    if request.method == "POST":
        with session_scope() as db:
            expense_categories = category_rows(db, user_id, "Depense")
            income_categories = category_rows(db, user_id, "Revenu")
            for category in expense_categories:
                upsert_expense_budget(db, user_id, month, category.name, form_float(f"expense_planned_{category.id}"))
            for category in income_categories:
                upsert_income_budget(db, user_id, month, category.name, form_float(f"income_planned_{category.id}"))
        flash("Budgets mis a jour.")
        return redirect(url_for("budgets", month=month))

    with session_scope() as db:
        expense_rows = budget_rows(db, user_id, month)
        income_rows = income_budget_rows(db, user_id, month)
    return render_template("budgets.html", expense_rows=expense_rows, income_rows=income_rows, month=month, months=BUDGET_MONTHS)


@app.route("/comptes")
def comptes():
    month = request.args.get("month") or current_month()
    with session_scope() as db:
        data = dashboard_month(db, current_user_id(), month)
    return render_template("accounts.html", data=data)


@app.post("/comptes/balances")
def update_balances():
    user_id = current_user_id()
    with session_scope() as db:
        for account in account_rows(db, user_id):
            account.initial_balance = form_float(f"initial_{account.id}")
    flash("Soldes initiaux mis a jour.")
    return redirect(request.referrer or url_for("comptes"))


@app.post("/comptes/add")
def add_account_from_accounts():
    user_id = current_user_id()
    name = (request.form.get("name") or "").strip()
    if name:
        with session_scope() as db:
            exists = db.execute(
                select(Account).where(Account.user_id == user_id, Account.name == name)
            ).scalar_one_or_none()
            if exists:
                flash("Ce compte existe deja.")
            else:
                initial_balance = form_float("initial_balance")
                db.add(Account(user_id=user_id, name=name, initial_balance=initial_balance))
                flash("Compte ajoute.")
    return redirect(url_for("comptes"))


@app.post("/accounts/<int:account_id>/edit")
def edit_account(account_id):
    user_id = current_user_id()
    new_name = (request.form.get("name") or "").strip()
    if not new_name:
        flash("Nom de compte obligatoire.")
        return redirect(request.referrer or url_for("comptes"))

    with session_scope() as db:
        account = db.execute(select(Account).where(Account.id == account_id, Account.user_id == user_id)).scalar_one_or_none()
        if not account:
            flash("Compte introuvable.")
            return redirect(request.referrer or url_for("comptes"))

        duplicate = db.execute(
            select(Account).where(Account.user_id == user_id, Account.name == new_name, Account.id != account.id)
        ).scalar_one_or_none()
        if duplicate:
            flash("Ce nom de compte existe deja.")
            return redirect(request.referrer or url_for("comptes"))

        old_name = account.name
        account.name = new_name
        account.initial_balance = form_float("initial_balance", account.initial_balance)

        if old_name != new_name:
            db.query(Transaction).filter(Transaction.user_id == user_id, Transaction.account == old_name).update(
                {Transaction.account: new_name},
                synchronize_session=False,
            )
            db.query(Transaction).filter(Transaction.user_id == user_id, Transaction.transfer_account == old_name).update(
                {Transaction.transfer_account: new_name},
                synchronize_session=False,
            )
            db.query(RecurringTemplate).filter(RecurringTemplate.user_id == user_id, RecurringTemplate.account == old_name).update(
                {RecurringTemplate.account: new_name},
                synchronize_session=False,
            )
        flash("Compte modifie.")
    return redirect(request.referrer or url_for("comptes"))


@app.route("/objectifs", methods=["GET", "POST"])
def objectifs():
    user_id = current_user_id()
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if not name:
            flash("Nom d'objectif obligatoire.")
            return redirect(url_for("objectifs"))
        with session_scope() as db:
            goal = SavingsGoal(user_id=user_id)
            update_savings_goal_from_form(goal)
            db.add(goal)
            flash("Objectif ajoute.")
        return redirect(url_for("objectifs"))

    with session_scope() as db:
        rows = db.execute(
            select(SavingsGoal)
            .where(SavingsGoal.user_id == user_id)
            .order_by(SavingsGoal.status, SavingsGoal.name)
        ).scalars().all()
    presets = [
        {"name": "Vacances", "target_amount": 1200, "category": "Projet"},
        {"name": "Urgence", "target_amount": 2000, "category": "Securite"},
        {"name": "Maison", "target_amount": 10000, "category": "Projet"},
        {"name": "Voiture", "target_amount": 5000, "category": "Projet"},
    ]
    return render_template("goals.html", goals=[savings_goal_to_dict(row) for row in rows], presets=presets)


@app.post("/objectifs/<int:goal_id>/edit")
def edit_objectif(goal_id):
    user_id = current_user_id()
    name = (request.form.get("name") or "").strip()
    if not name:
        flash("Nom d'objectif obligatoire.")
        return redirect(request.referrer or url_for("objectifs"))

    with session_scope() as db:
        goal = db.execute(
            select(SavingsGoal).where(SavingsGoal.id == goal_id, SavingsGoal.user_id == user_id)
        ).scalar_one_or_none()
        if not goal:
            flash("Objectif introuvable.")
            return redirect(url_for("objectifs"))
        update_savings_goal_from_form(goal)
        flash("Objectif modifie.")
    return redirect(request.referrer or url_for("objectifs"))


@app.post("/objectifs/<int:goal_id>/delete")
def delete_objectif(goal_id):
    user_id = current_user_id()
    with session_scope() as db:
        goal = db.execute(
            select(SavingsGoal).where(SavingsGoal.id == goal_id, SavingsGoal.user_id == user_id)
        ).scalar_one_or_none()
        if goal:
            db.delete(goal)
            flash("Objectif supprime.")
    return redirect(request.referrer or url_for("objectifs"))


@app.route("/categories", methods=["GET", "POST"])
def categories():
    user_id = current_user_id()
    if request.method == "POST":
        action = request.form.get("action")
        with session_scope() as db:
            if action == "category":
                name = (request.form.get("name") or "").strip()
                kind = request.form.get("kind") or "Depense"
                exists = db.execute(
                    select(Category).where(Category.user_id == user_id, Category.name == name, Category.kind == kind)
                ).scalar_one_or_none()
                if name and not exists:
                    db.add(Category(user_id=user_id, name=name, kind=kind))
                    if kind == "Depense":
                        for month in BUDGET_MONTHS:
                            db.add(MonthlyBudget(user_id=user_id, month=month, category=name, planned=0))
                    else:
                        for month in BUDGET_MONTHS:
                            db.add(IncomeBudget(user_id=user_id, month=month, category=name, planned=0))
                    flash("Categorie ajoutee.")
                elif exists:
                    flash("Cette categorie existe deja.")
            if action == "account":
                name = (request.form.get("name") or "").strip()
                exists = db.execute(
                    select(Account).where(Account.user_id == user_id, Account.name == name)
                ).scalar_one_or_none()
                if name and not exists:
                    initial_balance = form_float("initial_balance")
                    db.add(Account(user_id=user_id, name=name, initial_balance=initial_balance))
                    flash("Compte ajoute.")
                elif exists:
                    flash("Ce compte existe deja.")
        return redirect(url_for("categories"))

    with session_scope() as db:
        expense_categories = category_rows(db, user_id, "Depense")
        income_categories = category_rows(db, user_id, "Revenu")
        accounts = account_rows(db, user_id)
    return render_template(
        "categories.html",
        expense_categories=expense_categories,
        income_categories=income_categories,
        accounts=accounts,
    )


@app.post("/categories/<int:category_id>/edit")
def edit_category(category_id):
    user_id = current_user_id()
    new_name = (request.form.get("name") or "").strip()
    if not new_name:
        flash("Nom de categorie obligatoire.")
        return redirect(request.referrer or url_for("categories"))

    with session_scope() as db:
        category = db.execute(
            select(Category).where(Category.id == category_id, Category.user_id == user_id)
        ).scalar_one_or_none()
        if not category:
            flash("Categorie introuvable.")
            return redirect(request.referrer or url_for("categories"))

        duplicate = db.execute(
            select(Category).where(
                Category.user_id == user_id,
                Category.kind == category.kind,
                Category.name == new_name,
                Category.id != category.id,
            )
        ).scalar_one_or_none()
        if duplicate:
            flash("Cette categorie existe deja.")
            return redirect(request.referrer or url_for("categories"))

        old_name = category.name
        category.name = new_name
        if category.kind == "Depense":
            db.query(MonthlyBudget).filter(
                MonthlyBudget.user_id == user_id,
                MonthlyBudget.category == old_name,
            ).update({MonthlyBudget.category: new_name}, synchronize_session=False)
        else:
            db.query(IncomeBudget).filter(
                IncomeBudget.user_id == user_id,
                IncomeBudget.category == old_name,
            ).update({IncomeBudget.category: new_name}, synchronize_session=False)

        db.query(Transaction).filter(Transaction.user_id == user_id, Transaction.category == old_name).update(
            {Transaction.category: new_name},
            synchronize_session=False,
        )
        db.query(RecurringTemplate).filter(RecurringTemplate.user_id == user_id, RecurringTemplate.category == old_name).update(
            {RecurringTemplate.category: new_name},
            synchronize_session=False,
        )
        flash("Categorie modifiee.")
    return redirect(request.referrer or url_for("categories"))


@app.post("/accounts/<int:account_id>/delete")
def delete_account(account_id):
    user_id = current_user_id()
    with session_scope() as db:
        account = db.execute(select(Account).where(Account.id == account_id, Account.user_id == user_id)).scalar_one_or_none()
        if account:
            db.delete(account)
            flash("Compte supprime de la liste. Les anciennes transactions gardent leur libelle.")
    return redirect(request.referrer or url_for("categories"))


@app.post("/categories/<int:category_id>/delete")
def delete_category(category_id):
    user_id = current_user_id()
    with session_scope() as db:
        category = db.execute(
            select(Category).where(Category.id == category_id, Category.user_id == user_id)
        ).scalar_one_or_none()
        if category:
            if category.kind == "Depense":
                db.query(MonthlyBudget).filter(
                    MonthlyBudget.user_id == user_id,
                    MonthlyBudget.category == category.name,
                ).delete(synchronize_session=False)
            else:
                db.query(IncomeBudget).filter(
                    IncomeBudget.user_id == user_id,
                    IncomeBudget.category == category.name,
                ).delete(synchronize_session=False)
            db.delete(category)
            flash("Categorie supprimee de la liste. Les anciennes transactions gardent leur libelle.")
    return redirect(request.referrer or url_for("categories"))


@app.route("/reel-prevu")
def reel_prevu():
    with session_scope() as db:
        rows = planned_vs_actual(db, current_user_id())
    totals = {
        "income_planned": sum(row["income_planned"] for row in rows),
        "income_actual": sum(row["income_actual"] for row in rows),
        "outcome_planned": sum(row["outcome_planned"] for row in rows),
        "outcome_actual": sum(row["outcome_actual"] for row in rows),
    }
    return render_template("planned_actual.html", rows=rows, totals=totals)


@app.route("/previsions")
def previsions():
    flash("Previsions est maintenant fusionne avec le dashboard total.")
    return redirect(url_for("dashboard_total_view"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5055, debug=False)
