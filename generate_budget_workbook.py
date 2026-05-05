from datetime import date, datetime
from copy import copy

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.protection import WorkbookProtection

from budget_config import (
    ACCOUNTS,
    BUDGET_MONTHS,
    DASHBOARD_MONTHS,
    DEBT_DIRECTIONS,
    DEBT_STATUS,
    DEFAULT_BUDGETS,
    EXPENSE_CATEGORIES,
    FORECAST_MONTHS,
    HOUSE_MONTHS,
    INCOME_CATEGORIES,
    INITIAL_TRANSACTIONS,
    OUTPUT_FILE,
    PARAMETER_CAPACITY,
    RECURRING_TEMPLATES,
    TRANSACTION_CAPACITY,
    TYPES,
)
from workbook_helpers import add_table, apply_light_borders, euro, month_key, percent, set_widths, setup_sheet, style_header


wb = Workbook()
wb.remove(wb.active)
wb.calculation.calcMode = "auto"
wb.calculation.fullCalcOnLoad = True
wb.calculation.forceFullCalc = True
wb.security = WorkbookProtection(lockStructure=False)
ALL_CATEGORIES = list(dict.fromkeys(EXPENSE_CATEGORIES + INCOME_CATEGORIES))
CATEGORY_SLOT_COUNT = 60


def excel_month_key(date_ref):
    return f'YEAR({date_ref})&"-"&TEXT(MONTH({date_ref}),"00")'


TODAY_MONTH_KEY = excel_month_key("TODAY()")

ws_readme = wb.create_sheet("README")
ws_input = wb.create_sheet("Saisie")
ws_recurring = wb.create_sheet("Recurrences")
ws_tx = wb.create_sheet("Transactions")
ws_budget_grid = wb.create_sheet("Budget mensuel")
ws_budget = wb.create_sheet("Budget data")
ws_prev = wb.create_sheet("Previsions 12 mois")
ws_dash = wb.create_sheet("Dashboard mensuel")
ws_dash_total = wb.create_sheet("Dashboard total")
ws_accounts = wb.create_sheet("Comptes")
ws_categories = wb.create_sheet("Categories")
ws_score = wb.create_sheet("Scoring Alertes")
ws_period = wb.create_sheet("Analyse periodes")
ws_project = wb.create_sheet("Projet Maison")
ws_debts = wb.create_sheet("Dettes")
ws_import = wb.create_sheet("Import CSV")
ws_export = wb.create_sheet("Export_Public")
ws_params = wb.create_sheet("Parametres")

for ws in wb.worksheets:
    setup_sheet(ws)

# Categories
setup_sheet(ws_categories, "Categories")
ws_categories.append(["Categories depenses", "Categories revenus", "Toutes categories", "Compte"])
style_header(ws_categories[2])
for idx in range(PARAMETER_CAPACITY):
    row = idx + 3
    expense = EXPENSE_CATEGORIES[idx] if idx < len(EXPENSE_CATEGORIES) else ""
    income = INCOME_CATEGORIES[idx] if idx < len(INCOME_CATEGORIES) else ""
    account = ACCOUNTS[idx] if idx < len(ACCOUNTS) else ""
    ws_categories.append([expense, income, "", account])
for i in range(3, PARAMETER_CAPACITY + 3):
    ws_categories[f"C{i}"] = f'=A{i}'
for i in range(PARAMETER_CAPACITY + 3, PARAMETER_CAPACITY * 2 + 3):
    ws_categories[f"C{i}"] = f'=B{i - PARAMETER_CAPACITY}'
set_widths(ws_categories, {"A": 26, "B": 24, "C": 26, "D": 16, "F": 58})
ws_categories["F2"] = "Comment modifier"
ws_categories["F3"] = "Ajoute tes nouvelles categories dans A ou B. Les menus et les calculs les reprennent automatiquement."
ws_categories["F4"] = "Pour une depense avec budget dedie, utilise une des lignes libres visibles dans Budget mensuel."
ws_categories["F3"].alignment = Alignment(wrap_text=True)
ws_categories["F4"].alignment = Alignment(wrap_text=True)
add_table(ws_categories, "CategoriesListes", f"A2:D{PARAMETER_CAPACITY + 2}")

# Parameters
ws_params.append(["Categories depenses"])
for i in range(2, PARAMETER_CAPACITY + 2):
    ws_params[f"A{i}"] = f'=Categories!A{i + 1}'
ws_params["C1"] = "Categories revenus"
for i in range(2, PARAMETER_CAPACITY + 2):
    ws_params[f"C{i}"] = f'=Categories!B{i + 1}'
ws_params["E1"] = "Types"
for i, c in enumerate(TYPES, start=2):
    ws_params[f"E{i}"] = c
ws_params["G1"] = "Comptes"
for i in range(2, PARAMETER_CAPACITY + 2):
    ws_params[f"G{i}"] = f'=Categories!D{i + 1}'
ws_params["I1"] = "Sens dette"
for i, c in enumerate(DEBT_DIRECTIONS, start=2):
    ws_params[f"I{i}"] = c
ws_params["K1"] = "Statut dette"
for i, c in enumerate(DEBT_STATUS, start=2):
    ws_params[f"K{i}"] = c
ws_params["M1"] = "Toutes categories"
for i in range(2, PARAMETER_CAPACITY + 2):
    ws_params[f"M{i}"] = f'=Categories!A{i + 1}'
for i in range(PARAMETER_CAPACITY + 2, PARAMETER_CAPACITY * 2 + 2):
    ws_params[f"M{i}"] = f'=Categories!B{i - PARAMETER_CAPACITY + 1}'
style_header(ws_params[1])
set_widths(ws_params, {"A": 24, "C": 24, "E": 14, "G": 14, "I": 14, "K": 14, "M": 24})
ws_params["O1"] = "Comment modifier"
ws_params["O2"] = "Les listes viennent de l'onglet Categories."
ws_params["O3"] = "Ajoute une categorie dans Categories pour la retrouver dans les menus et les analyses."
ws_params["O2"].alignment = Alignment(wrap_text=True)
ws_params["O3"].alignment = Alignment(wrap_text=True)
ws_params.column_dimensions["O"].width = 60

# Quick input
setup_sheet(ws_input, "Saisie rapide")
ws_input["A2"] = "Date"
ws_input["B2"] = "Montant saisi"
ws_input["C2"] = "Type"
ws_input["D2"] = "Categorie"
ws_input["E2"] = "Montant transaction"
ws_input["F2"] = "Compte"
ws_input["G2"] = "Commentaire"
ws_input["H2"] = "Dette?"
ws_input["I2"] = "Sens dette"
ws_input["J2"] = "Tag projet"
style_header(ws_input[2])
quick_rows = 300
sample_input = [
    [None, None, None, None, None, None, None, "Non", None, None],
    [None, None, None, None, None, None, None, "Non", None, None],
]
for idx in range(quick_rows):
    excel_row = idx + 3
    sample = sample_input[idx] if idx < len(sample_input) else [None, None, None, None, None, None, None, "Non", None, None]
    ws_input.append(sample)
    ws_input[f"E{excel_row}"] = f'=IF(B{excel_row}="","",IF(C{excel_row}="Depense",-ABS(B{excel_row}),ABS(B{excel_row})))'
    ws_input[f"A{excel_row}"].number_format = "dd/mm/yyyy"
    euro(ws_input[f"B{excel_row}"])
    euro(ws_input[f"E{excel_row}"])
add_table(ws_input, "SaisieRapide", f"A2:J{quick_rows + 2}")
set_widths(ws_input, {"A": 12, "B": 18, "C": 12, "D": 24, "E": 20, "F": 12, "G": 32, "H": 9, "I": 13, "J": 14, "L": 54})
ws_input["L2"] = "Mode d'emploi"
ws_input["L3"] = "1. Renseigne Date, Montant saisi positif, Type, Categorie, Compte."
ws_input["L4"] = "2. Montant transaction devient negatif pour une depense et positif pour un revenu."
ws_input["L5"] = "3. Les lignes de saisie sont reprises automatiquement dans Transactions juste apres les donnees initiales."
ws_input["L6"] = "4. Pour un vrai bouton Ajouter, il faudrait passer en .xlsm avec macro VBA."
ws_input["L8"] = "Exemple maison: 01/05/2026 | 1100 | Depense | MaisonDZ(construction) | BNP | Apport maison."
for row in range(3, 7):
    ws_input[f"L{row}"].alignment = Alignment(wrap_text=True)
ws_input["L8"].alignment = Alignment(wrap_text=True)

for dv, rng in [
    (DataValidation(type="list", formula1=f"=Parametres!$E$2:$E${PARAMETER_CAPACITY}", allow_blank=True), f"C3:C{quick_rows + 2}"),
    (DataValidation(type="list", formula1=f"=Parametres!$M$2:$M${PARAMETER_CAPACITY * 2 + 1}", allow_blank=True), f"D3:D{quick_rows + 2}"),
    (DataValidation(type="list", formula1=f"=Parametres!$G$2:$G${PARAMETER_CAPACITY}", allow_blank=True), f"F3:F{quick_rows + 2}"),
    (DataValidation(type="list", formula1='"Oui,Non"', allow_blank=True), f"H3:H{quick_rows + 2}"),
    (DataValidation(type="list", formula1=f"=Parametres!$I$2:$I${PARAMETER_CAPACITY}", allow_blank=True), f"I3:I{quick_rows + 2}"),
]:
    ws_input.add_data_validation(dv)
    dv.add(rng)

# Recurring transactions
setup_sheet(ws_recurring, "Transactions recurrentes")
template_headers = ["Actif", "Nom", "Jour", "Montant", "Type", "Categorie", "Compte", "Commentaire", "Debut", "Fin"]
ws_recurring.append(template_headers)
style_header(ws_recurring[2])
recurring_template_rows = 100
recurring_months = BUDGET_MONTHS + ["2027-01", "2027-02"]
for idx in range(recurring_template_rows):
    row = idx + 3
    template = RECURRING_TEMPLATES[idx] if idx < len(RECURRING_TEMPLATES) else ("Non", "", "", "", "", "", "", "", "", "")
    ws_recurring.append(template)
    euro(ws_recurring[f"D{row}"])
add_table(ws_recurring, "Recurrentes", f"A2:J{recurring_template_rows + 2}")
set_widths(ws_recurring, {"A": 9, "B": 20, "C": 8, "D": 16, "E": 12, "F": 24, "G": 12, "H": 28, "I": 14, "J": 14, "L": 13, "M": 10, "N": 16, "O": 12, "P": 14, "Q": 24, "R": 12, "S": 28, "T": 9, "U": 13, "V": 14})
ws_recurring["L2"] = "Date"
ws_recurring["M2"] = "Mois"
ws_recurring["N2"] = "Montant"
ws_recurring["O2"] = "Type"
ws_recurring["P2"] = "Categorie"
ws_recurring["Q2"] = "Compte"
ws_recurring["R2"] = "Commentaire"
ws_recurring["S2"] = "Dette?"
ws_recurring["T2"] = "Sens dette"
ws_recurring["U2"] = "Tag projet"
style_header(ws_recurring[2][11:21])
generated_recurring_rows = recurring_template_rows * len(recurring_months)
generated_start_row = 3
for idx in range(generated_recurring_rows):
    output_row = generated_start_row + idx
    template_row = 3 + (idx // len(recurring_months))
    month = recurring_months[idx % len(recurring_months)]
    first_day = f'DATE(VALUE(LEFT("{month}",4)),VALUE(RIGHT("{month}",2)),1)'
    start_month = f'IF($I${template_row}="","0000-00",IF(ISNUMBER($I${template_row}),{excel_month_key(f"$I${template_row}")},$I${template_row}))'
    end_month = f'IF($J${template_row}="","9999-12",IF(ISNUMBER($J${template_row}),{excel_month_key(f"$J${template_row}")},$J${template_row}))'
    active_condition = f'AND($A${template_row}="Oui",$C${template_row}<>"","{month}">={start_month},"{month}"<={end_month},"{month}"<={TODAY_MONTH_KEY})'
    ws_recurring[f"L{output_row}"] = f'=IF({active_condition},DATE(VALUE(LEFT("{month}",4)),VALUE(RIGHT("{month}",2)),MIN($C${template_row},DAY(EOMONTH({first_day},0)))),"")'
    ws_recurring[f"M{output_row}"] = f'=IF(L{output_row}="","",{excel_month_key(f"L{output_row}")})'
    ws_recurring[f"N{output_row}"] = f'=IF(L{output_row}="","",IF($E${template_row}="Depense",-ABS($D${template_row}),ABS($D${template_row})))'
    ws_recurring[f"O{output_row}"] = f'=IF(L{output_row}="","",$E${template_row})'
    ws_recurring[f"P{output_row}"] = f'=IF(L{output_row}="","",$F${template_row})'
    ws_recurring[f"Q{output_row}"] = f'=IF(L{output_row}="","",$G${template_row})'
    ws_recurring[f"R{output_row}"] = f'=IF(L{output_row}="","",$H${template_row})'
    ws_recurring[f"S{output_row}"] = "Non"
    ws_recurring[f"T{output_row}"] = ""
    ws_recurring[f"U{output_row}"] = f'=IF(P{output_row}="MaisonDZ(construction)","MaisonDZ",IF(P{output_row}="Investissement","Investissement",""))'
    ws_recurring[f"L{output_row}"].number_format = "dd/mm/yyyy"
    euro(ws_recurring[f"N{output_row}"])
add_table(ws_recurring, "RecurrentesGenerees", f"L2:U{generated_start_row + generated_recurring_rows - 1}")

for dv, rng in [
    (DataValidation(type="list", formula1='"Oui,Non"', allow_blank=True), f"A3:A{recurring_template_rows + 2}"),
    (DataValidation(type="list", formula1=f"=Parametres!$E$2:$E${PARAMETER_CAPACITY}", allow_blank=True), f"E3:E{recurring_template_rows + 2}"),
    (DataValidation(type="list", formula1=f"=Parametres!$M$2:$M${PARAMETER_CAPACITY * 2 + 1}", allow_blank=True), f"F3:F{recurring_template_rows + 2}"),
    (DataValidation(type="list", formula1=f"=Parametres!$G$2:$G${PARAMETER_CAPACITY}", allow_blank=True), f"G3:G{recurring_template_rows + 2}"),
]:
    ws_recurring.add_data_validation(dv)
    dv.add(rng)
recurring_note_row = recurring_template_rows + 5
ws_recurring[f"A{recurring_note_row}"] = "Note"
ws_recurring[f"A{recurring_note_row + 1}"] = "Remplis les lignes du tableau Recurrentes. Actif=Oui genere automatiquement les lignes dans Transactions quand le mois est arrive."
ws_recurring[f"A{recurring_note_row + 2}"] = f"Tu as {recurring_template_rows} lignes de recurrences pretes a l'emploi."
ws_recurring[f"A{recurring_note_row + 1}"].alignment = Alignment(wrap_text=True)
ws_recurring[f"A{recurring_note_row + 2}"].alignment = Alignment(wrap_text=True)

# Transactions
tx_headers = ["Date", "Mois", "Annee", "Trimestre", "Montant", "Type", "Categorie", "Compte", "Commentaire", "Dette?", "Sens dette", "Tag projet"]
ws_tx.append(tx_headers)
style_header(ws_tx[1])
last_tx_row = TRANSACTION_CAPACITY + 1
for row_idx, (d, amount, typ, cat, account, comment) in enumerate(INITIAL_TRANSACTIONS, start=2):
    is_debt = "Oui" if cat == "Dettes" or "Dette" in comment else "Non"
    debt_dir = "A recevoir" if is_debt == "Oui" and amount < 0 else ""
    project = "MaisonDZ" if cat == "MaisonDZ(construction)" else ("Investissement" if cat == "Investissement" else "")
    ws_tx.append([d, month_key(d), d.year, f"T{((d.month - 1) // 3) + 1}", amount, typ, cat, account, comment, is_debt, debt_dir, project])

for row in range(len(INITIAL_TRANSACTIONS) + 2, TRANSACTION_CAPACITY + 2):
    input_row = row - len(INITIAL_TRANSACTIONS) + 1
    recurring_row = row - len(INITIAL_TRANSACTIONS) - quick_rows + 1
    if input_row <= quick_rows + 2:
        ws_tx.append([
            f'=IF(Saisie!A{input_row}="","",Saisie!A{input_row})',
            f'=IF(A{row}="","",{excel_month_key(f"A{row}")})',
            f'=IF(A{row}="","",YEAR(A{row}))',
            f'=IF(A{row}="","","T"&ROUNDUP(MONTH(A{row})/3,0))',
            f'=IF(Saisie!B{input_row}="","",IF(Saisie!C{input_row}="Depense",-ABS(Saisie!B{input_row}),ABS(Saisie!B{input_row})))',
            f'=IF(Saisie!C{input_row}="","",Saisie!C{input_row})',
            f'=IF(Saisie!D{input_row}="","",Saisie!D{input_row})',
            f'=IF(Saisie!F{input_row}="","",Saisie!F{input_row})',
            f'=IF(Saisie!G{input_row}="","",Saisie!G{input_row})',
            f'=IF(Saisie!H{input_row}="","Non",Saisie!H{input_row})',
            f'=IF(Saisie!I{input_row}="","",Saisie!I{input_row})',
            f'=IF(Saisie!J{input_row}="","",Saisie!J{input_row})',
        ])
    elif recurring_row <= generated_recurring_rows + 2:
        ws_tx.append([
            f'=IF(Recurrences!L{recurring_row}="","",Recurrences!L{recurring_row})',
            f'=IF(A{row}="","",{excel_month_key(f"A{row}")})',
            f'=IF(A{row}="","",YEAR(A{row}))',
            f'=IF(A{row}="","","T"&ROUNDUP(MONTH(A{row})/3,0))',
            f'=IF(Recurrences!N{recurring_row}="","",Recurrences!N{recurring_row})',
            f'=IF(Recurrences!O{recurring_row}="","",Recurrences!O{recurring_row})',
            f'=IF(Recurrences!P{recurring_row}="","",Recurrences!P{recurring_row})',
            f'=IF(Recurrences!Q{recurring_row}="","",Recurrences!Q{recurring_row})',
            f'=IF(Recurrences!R{recurring_row}="","",Recurrences!R{recurring_row})',
            f'=IF(Recurrences!S{recurring_row}="","Non",Recurrences!S{recurring_row})',
            f'=IF(Recurrences!T{recurring_row}="","",Recurrences!T{recurring_row})',
            f'=IF(Recurrences!U{recurring_row}="","",Recurrences!U{recurring_row})',
        ])
    else:
        ws_tx.append([
            None,
            f'=IF(A{row}="","",{excel_month_key(f"A{row}")})',
            f'=IF(A{row}="","",YEAR(A{row}))',
            f'=IF(A{row}="","","T"&ROUNDUP(MONTH(A{row})/3,0))',
            None,
            None,
            None,
            None,
            None,
            "Non",
            None,
            None,
        ])

for row in ws_tx.iter_rows(min_row=2, max_row=last_tx_row, min_col=1, max_col=12):
    row[0].number_format = "dd/mm/yyyy"
    euro(row[4])
add_table(ws_tx, "Transactions", f"A1:L{TRANSACTION_CAPACITY + 1}")
set_widths(ws_tx, {"A": 12, "B": 10, "C": 9, "D": 10, "E": 18, "F": 11, "G": 24, "H": 12, "I": 32, "J": 9, "K": 13, "L": 16})
ws_tx.freeze_panes = "A2"

dv_type = DataValidation(type="list", formula1=f"=Parametres!$E$2:$E${PARAMETER_CAPACITY}", allow_blank=True)
dv_cat = DataValidation(type="list", formula1=f"=Parametres!$M$2:$M${PARAMETER_CAPACITY * 2 + 1}", allow_blank=True)
dv_account = DataValidation(type="list", formula1=f"=Parametres!$G$2:$G${PARAMETER_CAPACITY}", allow_blank=True)
dv_yesno = DataValidation(type="list", formula1='"Oui,Non"', allow_blank=True)
dv_debt_dir = DataValidation(type="list", formula1=f"=Parametres!$I$2:$I${PARAMETER_CAPACITY}", allow_blank=True)
for dv, rng in [(dv_type, f"F2:F{last_tx_row}"), (dv_cat, f"G2:G{last_tx_row}"), (dv_account, f"H2:H{last_tx_row}"), (dv_yesno, f"J2:J{last_tx_row}"), (dv_debt_dir, f"K2:K{last_tx_row}")]:
    ws_tx.add_data_validation(dv)
    dv.add(rng)
ws_tx.conditional_formatting.add(f"E2:E{last_tx_row}", CellIsRule(operator="lessThan", formula=["0"], fill=PatternFill("solid", fgColor="FEE2E2")))
ws_tx.conditional_formatting.add(f"E2:E{last_tx_row}", CellIsRule(operator="greaterThan", formula=["0"], fill=PatternFill("solid", fgColor="DCFCE7")))

# Budget grid
setup_sheet(ws_budget_grid, "Budget mensuel 2026")
month_names = {
    "01": "Janvier",
    "02": "Fevrier",
    "03": "Mars",
    "04": "Avril",
    "05": "Mai",
    "06": "Juin",
    "07": "Juillet",
    "08": "Aout",
    "09": "Septembre",
    "10": "Octobre",
    "11": "Novembre",
    "12": "Decembre",
}
budget_cell_by_month_cat = {}
block_width = 5
block_height = CATEGORY_SLOT_COUNT + 3
for idx, month in enumerate(BUDGET_MONTHS):
    block_row = 3 + (idx // 3) * (block_height + 2)
    block_col = 1 + (idx % 3) * (block_width + 1)
    month_label = f"{month_names[month[-2:]]} {month[:4]}"
    title_cell = ws_budget_grid.cell(block_row, block_col, month_label)
    title_cell.font = Font(size=14, bold=True, color="1F2937")
    headers = ["Categorie", "Budget prevu", "Reel", "Ecart", "%"]
    for offset, header in enumerate(headers):
        ws_budget_grid.cell(block_row + 1, block_col + offset, header)
    style_header(ws_budget_grid[block_row + 1][block_col - 1 : block_col - 1 + len(headers)])
    for slot in range(CATEGORY_SLOT_COUNT):
        cat_idx = block_row + 2 + slot
        cat = EXPENSE_CATEGORIES[slot] if slot < len(EXPENSE_CATEGORIES) else ""
        budget_cell = ws_budget_grid.cell(cat_idx, block_col + 1)
        ws_budget_grid.cell(cat_idx, block_col, f"=Categories!A{slot + 3}")
        budget_cell.value = 0 if month in {"2026-01", "2026-02"} else DEFAULT_BUDGETS.get(cat, 0)
        ws_budget_grid.cell(cat_idx, block_col + 2, f'=-SUMIFS(Transactions[Montant],Transactions[Mois],"{month}",Transactions[Categorie],{ws_budget_grid.cell(cat_idx, block_col).coordinate},Transactions[Type],"Depense")')
        ws_budget_grid.cell(cat_idx, block_col + 3, f"={budget_cell.coordinate}-{ws_budget_grid.cell(cat_idx, block_col + 2).coordinate}")
        ws_budget_grid.cell(cat_idx, block_col + 4, f'=IF({budget_cell.coordinate}=0,IF({ws_budget_grid.cell(cat_idx, block_col + 2).coordinate}>0,1,0),{ws_budget_grid.cell(cat_idx, block_col + 2).coordinate}/{budget_cell.coordinate}-1)')
        euro(budget_cell)
        euro(ws_budget_grid.cell(cat_idx, block_col + 2))
        euro(ws_budget_grid.cell(cat_idx, block_col + 3))
        percent(ws_budget_grid.cell(cat_idx, block_col + 4))
        budget_cell_by_month_cat[(month, slot)] = budget_cell.coordinate
set_widths(
    ws_budget_grid,
    {
        "A": 22,
        "B": 13,
        "C": 12,
        "D": 12,
        "E": 9,
        "G": 22,
        "H": 13,
        "I": 12,
        "J": 12,
        "K": 9,
        "M": 22,
        "N": 13,
        "O": 12,
        "P": 12,
        "Q": 9,
    },
)

# Budget
budget_headers = ["Mois", "Categorie", "Budget prevu", "Reel depenses", "Reel revenus", "Ecart", "% depassement", "Alerte"]
ws_budget.append(budget_headers)
style_header(ws_budget[1])
for m in BUDGET_MONTHS:
    for slot in range(CATEGORY_SLOT_COUNT):
        row = ws_budget.max_row + 1
        ws_budget.append([
            m,
            f"=Categories!A{slot + 3}",
            f"='Budget mensuel'!{budget_cell_by_month_cat[(m, slot)]}",
            f'=-SUMIFS(Transactions[Montant],Transactions[Mois],A{row},Transactions[Categorie],B{row},Transactions[Type],"Depense")',
            f'=SUMIFS(Transactions[Montant],Transactions[Mois],A{row},Transactions[Categorie],B{row},Transactions[Type],"Revenu")',
            f"=C{row}-D{row}",
            f"=IF(C{row}=0,IF(D{row}>0,1,0),D{row}/C{row}-1)",
            f'=IF(G{row}>0.2,"Alerte >20%",IF(G{row}>0,"A surveiller","OK"))',
        ])
for row in ws_budget.iter_rows(min_row=2, max_row=ws_budget.max_row, min_col=3, max_col=7):
    for c in row[:4]:
        euro(c)
    percent(row[4])
add_table(ws_budget, "BudgetMensuel", f"A1:H{ws_budget.max_row}")
set_widths(ws_budget, {"A": 10, "B": 24, "C": 14, "D": 14, "E": 14, "F": 12, "G": 14, "H": 14})
ws_budget.freeze_panes = "A2"
ws_budget.conditional_formatting.add(f"H2:H{ws_budget.max_row}", FormulaRule(formula=['$H2="Alerte >20%"'], fill=PatternFill("solid", fgColor="FCA5A5")))

# Forecast
setup_sheet(ws_prev, "Previsions 12 mois")
prev_headers = ["Mois", "Revenus prevus", "Depenses prevues", "Dont projet maison", "Epargne prevue", "Solde cumul prevu", "Notes"]
ws_prev.append(prev_headers)
style_header(ws_prev[2])
for i, m in enumerate(FORECAST_MONTHS, start=3):
    is_empty_start = m in {"2026-01", "2026-02", "2026-03"}
    ws_prev.append([
        m,
        0 if is_empty_start else (2687.77 if m == "2026-05" else 2487.77),
        f'=SUMIFS(BudgetMensuel[Budget prevu],BudgetMensuel[Mois],A{i})',
        f'=SUMIFS(BudgetMensuel[Budget prevu],BudgetMensuel[Mois],A{i},BudgetMensuel[Categorie],"MaisonDZ(construction)")',
        f"=B{i}-C{i}",
        f"=E{i}" if i == 3 else f"=F{i-1}+E{i}",
        "",
    ])
last_forecast_row = 2 + len(FORECAST_MONTHS)
for row in ws_prev.iter_rows(min_row=3, max_row=last_forecast_row, min_col=2, max_col=6):
    for c in row:
        euro(c)
add_table(ws_prev, "Previsions12Mois", f"A2:G{last_forecast_row}")
set_widths(ws_prev, {"A": 10, "B": 16, "C": 17, "D": 15, "E": 14, "F": 17, "G": 28})

# Project house
setup_sheet(ws_project, "Projet MaisonDZ - 1100 EUR / mois sur 10 mois")
house_headers = ["Mois", "Apport prevu", "Apport reel", "Cumul prevu", "Cumul reel", "Objectif", "% progression", "Ecart"]
ws_project.append(house_headers)
style_header(ws_project[2])
for i, m in enumerate(HOUSE_MONTHS, start=3):
    ws_project.append([
        m,
        0 if m == "2026-04" else 1100,
        f'=-SUMIFS(Transactions[Montant],Transactions[Mois],A{i},Transactions[Categorie],"MaisonDZ(construction)")',
        f"=SUM($B$3:B{i})",
        f"=SUM($C$3:C{i})",
        11000,
        f"=E{i}/F{i}",
        f"=E{i}-D{i}",
    ])
for row in ws_project.iter_rows(min_row=3, max_row=2 + len(HOUSE_MONTHS), min_col=2, max_col=8):
    for c in [*row[:4], row[5]]:
        euro(c)
    percent(row[4])
add_table(ws_project, "ProjetMaison", f"A2:H{2 + len(HOUSE_MONTHS)}")
set_widths(ws_project, {"A": 10, "B": 14, "C": 14, "D": 14, "E": 14, "F": 12, "G": 14, "H": 12})

house_chart = LineChart()
house_chart.title = "Progression construction maison"
house_chart.y_axis.title = "EUR"
house_chart.x_axis.title = "Mois"
house_data = Reference(ws_project, min_col=4, max_col=6, min_row=2, max_row=2 + len(HOUSE_MONTHS))
house_cats = Reference(ws_project, min_col=1, min_row=3, max_row=2 + len(HOUSE_MONTHS))
house_chart.add_data(house_data, titles_from_data=True)
house_chart.set_categories(house_cats)
house_chart.height = 8
house_chart.width = 18
ws_project.add_chart(house_chart, "J2")

# Debts
setup_sheet(ws_debts, "Suivi des dettes")
debt_headers = ["Date", "Tiers", "Montant", "Sens", "Statut", "Echeance", "Compte", "Commentaire"]
ws_debts.append(debt_headers)
style_header(ws_debts[2])
debt_rows = [
    (date(2026, 4, 1), "A completer", 541.50, "A recevoir", "Ouverte", "", "Cash", "Dette notee: ca me revient"),
    (date(2026, 4, 24), "A completer", 200.00, "A recevoir", "Ouverte", "", "Cash", "Dette notee: ca me revient"),
    (date(2026, 4, 6), "A completer", 17.00, "A recevoir", "Ouverte", "", "Bourso", "Dette notee: ca me revient"),
]
for r in debt_rows:
    ws_debts.append(r)
for row in range(6, 106):
    ws_debts.append([None, None, None, None, None, None, None, None])
for row in ws_debts.iter_rows(min_row=3, max_row=105, min_col=1, max_col=8):
    row[0].number_format = "dd/mm/yyyy"
    euro(row[2])
add_table(ws_debts, "Dettes", "A2:H105")
set_widths(ws_debts, {"A": 12, "B": 18, "C": 12, "D": 13, "E": 12, "F": 12, "G": 12, "H": 32})
ws_debts["J2"] = "Total a recevoir ouvert"
ws_debts["K2"] = '=SUMIFS(Dettes[Montant],Dettes[Sens],"A recevoir",Dettes[Statut],"Ouverte")'
ws_debts["J3"] = "Total a payer ouvert"
ws_debts["K3"] = '=SUMIFS(Dettes[Montant],Dettes[Sens],"A payer",Dettes[Statut],"Ouverte")'
euro(ws_debts["K2"])
euro(ws_debts["K3"])

dv_debt_status = DataValidation(type="list", formula1=f"=Parametres!$K$2:$K${PARAMETER_CAPACITY}", allow_blank=True)
dv_debt_sens = DataValidation(type="list", formula1=f"=Parametres!$I$2:$I${PARAMETER_CAPACITY}", allow_blank=True)
for dv, rng in [(dv_debt_sens, "D3:D105"), (dv_debt_status, "E3:E105")]:
    ws_debts.add_data_validation(dv)
    dv.add(rng)

# Dashboard monthly
setup_sheet(ws_dash, "Dashboard mensuel")
ws_dash["A2"] = "Mois analyse"
ws_dash["B2"] = f"={TODAY_MONTH_KEY}"
dv_dash_month = DataValidation(type="list", formula1=f'"{",".join(BUDGET_MONTHS)}"', allow_blank=False)
ws_dash.add_data_validation(dv_dash_month)
dv_dash_month.add("B2")
ws_dash["A4"] = "Revenus"
ws_dash["B4"] = '=SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Revenu")'
ws_dash["A5"] = "Depenses"
ws_dash["B5"] = '=-SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Depense")'
ws_dash["A6"] = "Cashflow"
ws_dash["B6"] = "=B4-B5"
ws_dash["A7"] = "Taux epargne"
ws_dash["B7"] = '=IF(B4=0,0,B6/B4)'
ws_dash["A8"] = "Reste a vivre hors dettes/invest/maison"
ws_dash["B8"] = '=B4-(-SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Depense",Transactions[Categorie],"<>Dettes",Transactions[Categorie],"<>Investissement",Transactions[Categorie],"<>MaisonDZ(construction)"))'
ws_dash["A9"] = "Score discipline budget"
ws_dash["B9"] = '=MAX(0,100-COUNTIFS(BudgetMensuel[Mois],$B$2,BudgetMensuel[Alerte],"Alerte >20%")*10-COUNTIFS(BudgetMensuel[Mois],$B$2,BudgetMensuel[Alerte],"A surveiller")*3)'
ws_dash["A10"] = "Score epargne"
ws_dash["B10"] = '=MIN(100,MAX(0,B7*400))'
ws_dash["A11"] = "Alerte fastfood"
ws_dash["B11"] = '=IF(-SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Categorie],"Fastfood/restau")>120,"Alerte budget fastfood","OK")'
for cell in ["B4", "B5", "B6", "B8"]:
    euro(ws_dash[cell])
for cell in ["B7"]:
    percent(ws_dash[cell])
for row in range(4, 12):
    ws_dash[f"A{row}"].font = Font(bold=True)
ws_dash["B9"].number_format = "0"
ws_dash["B10"].number_format = "0"

ws_dash["D2"] = "Categorie"
ws_dash["E2"] = "Depenses mois"
for i in range(3, CATEGORY_SLOT_COUNT + 3):
    ws_dash[f"D{i}"] = f"=Categories!A{i}"
    ws_dash[f"E{i}"] = f'=-SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Categorie],D{i},Transactions[Type],"Depense")'
    euro(ws_dash[f"E{i}"])
style_header(ws_dash[2][3:5])
add_table(ws_dash, "DashDepensesCategorie", f"D2:E{CATEGORY_SLOT_COUNT + 2}")

ws_dash["G2"] = "Mois"
ws_dash["H2"] = "Revenus"
ws_dash["I2"] = "Depenses"
ws_dash["J2"] = "Cashflow"
ws_dash["K2"] = "Epargne nette"
for i, m in enumerate(DASHBOARD_MONTHS, start=3):
    ws_dash[f"G{i}"] = m
    ws_dash[f"H{i}"] = f'=SUMIFS(Transactions[Montant],Transactions[Mois],G{i},Transactions[Type],"Revenu")'
    ws_dash[f"I{i}"] = f'=-SUMIFS(Transactions[Montant],Transactions[Mois],G{i},Transactions[Type],"Depense")'
    ws_dash[f"J{i}"] = f"=H{i}-I{i}"
    ws_dash[f"K{i}"] = f"=J{i}"
    for c in "HIJK":
        euro(ws_dash[f"{c}{i}"])
style_header(ws_dash[2][6:11])
add_table(ws_dash, "DashMensuel", "G2:K14")
set_widths(ws_dash, {"A": 30, "B": 18, "D": 24, "E": 14, "G": 10, "H": 12, "I": 12, "J": 12, "K": 14})

pie = PieChart()
pie.title = "Repartition des depenses"
pie_data = Reference(ws_dash, min_col=5, min_row=2, max_row=2 + CATEGORY_SLOT_COUNT)
pie_labels = Reference(ws_dash, min_col=4, min_row=3, max_row=2 + CATEGORY_SLOT_COUNT)
pie.add_data(pie_data, titles_from_data=True)
pie.set_categories(pie_labels)
pie.dataLabels = DataLabelList()
pie.dataLabels.showPercent = True
pie.height = 8
pie.width = 12
ws_dash.add_chart(pie, "A14")

bar = BarChart()
bar.title = "Budget vs reel par categorie"
bar.y_axis.title = "EUR"
bar.x_axis.title = "Categorie"
bar_data = Reference(ws_budget, min_col=3, max_col=4, min_row=1, max_row=18)
bar_cats = Reference(ws_budget, min_col=2, min_row=2, max_row=18)
bar.add_data(bar_data, titles_from_data=True)
bar.set_categories(bar_cats)
bar.height = 8
bar.width = 16
ws_dash.add_chart(bar, "J16")

line = LineChart()
line.title = "Evolution mensuelle"
line.y_axis.title = "EUR"
line_data = Reference(ws_dash, min_col=8, max_col=10, min_row=2, max_row=14)
line_cats = Reference(ws_dash, min_col=7, min_row=3, max_row=14)
line.add_data(line_data, titles_from_data=True)
line.set_categories(line_cats)
line.height = 8
line.width = 16
ws_dash.add_chart(line, "A31")

# Dashboard total
setup_sheet(ws_dash_total, "Dashboard total")
ws_dash_total["A2"] = "Periode"
ws_dash_total["B2"] = "Toutes transactions"
ws_dash_total["A4"] = "Revenus total"
ws_dash_total["B4"] = '=SUMIFS(Transactions[Montant],Transactions[Type],"Revenu")'
ws_dash_total["A5"] = "Depenses total"
ws_dash_total["B5"] = '=-SUMIFS(Transactions[Montant],Transactions[Type],"Depense")'
ws_dash_total["A6"] = "Cashflow total"
ws_dash_total["B6"] = "=B4-B5"
ws_dash_total["A7"] = "Taux epargne global"
ws_dash_total["B7"] = '=IF(B4=0,0,B6/B4)'
for cell in ["B4", "B5", "B6"]:
    euro(ws_dash_total[cell])
percent(ws_dash_total["B7"])
for row in range(4, 8):
    ws_dash_total[f"A{row}"].font = Font(bold=True)

ws_dash_total["D2"] = "Categorie"
ws_dash_total["E2"] = "Depenses total"
for i in range(3, CATEGORY_SLOT_COUNT + 3):
    ws_dash_total[f"D{i}"] = f"=Categories!A{i}"
    ws_dash_total[f"E{i}"] = f'=-SUMIFS(Transactions[Montant],Transactions[Categorie],D{i},Transactions[Type],"Depense")'
    euro(ws_dash_total[f"E{i}"])
style_header(ws_dash_total[2][3:5])
add_table(ws_dash_total, "DashTotalDepensesCategorie", f"D2:E{CATEGORY_SLOT_COUNT + 2}")

ws_dash_total["G2"] = "Compte"
ws_dash_total["H2"] = "Entrees"
ws_dash_total["I2"] = "Sorties"
ws_dash_total["J2"] = "Net"
for i in range(3, PARAMETER_CAPACITY + 3):
    ws_dash_total[f"G{i}"] = f"=Categories!D{i}"
    ws_dash_total[f"H{i}"] = f'=IF(G{i}="","",SUMIFS(Transactions[Montant],Transactions[Compte],G{i},Transactions[Type],"Revenu"))'
    ws_dash_total[f"I{i}"] = f'=IF(G{i}="","",-SUMIFS(Transactions[Montant],Transactions[Compte],G{i},Transactions[Type],"Depense"))'
    ws_dash_total[f"J{i}"] = f'=IF(G{i}="","",H{i}-I{i})'
    for c in "HIJ":
        euro(ws_dash_total[f"{c}{i}"])
style_header(ws_dash_total[2][6:10])
add_table(ws_dash_total, "DashTotalComptes", f"G2:J{PARAMETER_CAPACITY + 2}")
set_widths(ws_dash_total, {"A": 24, "B": 18, "D": 24, "E": 14, "G": 16, "H": 14, "I": 14, "J": 12})

# Accounts
setup_sheet(ws_accounts, "Comptes")
ws_accounts["A2"] = "Mois analyse"
ws_accounts["B2"] = "='Dashboard mensuel'!B2"
accounts_headers = ["Compte", "Entrees mois", "Sorties mois", "Net mois", "Entrees total", "Sorties total", "Net total"]
for col, header in enumerate(accounts_headers, start=1):
    ws_accounts.cell(4, col, header)
style_header(ws_accounts[4])
for i in range(5, PARAMETER_CAPACITY + 5):
    category_row = i - 2
    ws_accounts[f"A{i}"] = f"=Categories!D{category_row}"
    ws_accounts[f"B{i}"] = f'=IF(A{i}="","",SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Compte],A{i},Transactions[Type],"Revenu"))'
    ws_accounts[f"C{i}"] = f'=IF(A{i}="","",-SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Compte],A{i},Transactions[Type],"Depense"))'
    ws_accounts[f"D{i}"] = f'=IF(A{i}="","",B{i}-C{i})'
    ws_accounts[f"E{i}"] = f'=IF(A{i}="","",SUMIFS(Transactions[Montant],Transactions[Compte],A{i},Transactions[Type],"Revenu"))'
    ws_accounts[f"F{i}"] = f'=IF(A{i}="","",-SUMIFS(Transactions[Montant],Transactions[Compte],A{i},Transactions[Type],"Depense"))'
    ws_accounts[f"G{i}"] = f'=IF(A{i}="","",E{i}-F{i})'
    for c in "BCDEFG":
        euro(ws_accounts[f"{c}{i}"])
add_table(ws_accounts, "SuiviComptes", f"A4:G{PARAMETER_CAPACITY + 4}")
set_widths(ws_accounts, {"A": 16, "B": 14, "C": 14, "D": 12, "E": 14, "F": 14, "G": 12})

# Financial scoring and alerts
setup_sheet(ws_score, "Scoring financier et alertes")
ws_score["A2"] = "Mois analyse"
ws_score["B2"] = "='Dashboard mensuel'!B2"
ws_score["A4"] = "Score discipline budget"
ws_score["B4"] = '=MAX(0,100-COUNTIFS(BudgetMensuel[Mois],$B$2,BudgetMensuel[Alerte],"Alerte >20%")*15-COUNTIFS(BudgetMensuel[Mois],$B$2,BudgetMensuel[Alerte],"A surveiller")*5)'
ws_score["A5"] = "Score epargne"
ws_score["B5"] = '=MIN(100,MAX(0,IF(SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Revenu")=0,0,(SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Revenu")+SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Depense"))/SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Revenu")*400)))'
ws_score["A6"] = "Score cashflow"
ws_score["B6"] = '=IF(SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Revenu")+SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Depense")>=0,100,40)'
ws_score["A7"] = "Score global"
ws_score["B7"] = "=ROUND(AVERAGE(B4:B6),0)"
ws_score["A9"] = "Revenus"
ws_score["B9"] = '=SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Revenu")'
ws_score["A10"] = "Depenses"
ws_score["B10"] = '=-SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Type],"Depense")'
ws_score["A11"] = "Cashflow"
ws_score["B11"] = "=B9-B10"
ws_score["A12"] = "Taux epargne"
ws_score["B12"] = '=IF(B9=0,0,B11/B9)'
for cell in ["B9", "B10", "B11"]:
    euro(ws_score[cell])
percent(ws_score["B12"])
for row in range(4, 13):
    ws_score[f"A{row}"].font = Font(bold=True)

ws_score["D2"] = "Alerte"
ws_score["E2"] = "Etat"
style_header(ws_score[2][3:5])
alerts = [
    ("Depassement budget >20%", '=IF(COUNTIFS(BudgetMensuel[Mois],$B$2,BudgetMensuel[Alerte],"Alerte >20%")>0,"ALERTE","OK")'),
    ("Fastfood/restau > budget", '=IF(-SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Categorie],"Fastfood/restau")>SUMIFS(BudgetMensuel[Budget prevu],BudgetMensuel[Mois],$B$2,BudgetMensuel[Categorie],"Fastfood/restau"),"ALERTE","OK")'),
    ("Cashflow negatif", '=IF($B$11<0,"ALERTE","OK")'),
    ("Aucun revenu saisi", '=IF($B$9=0,"ALERTE","OK")'),
    ("Dette a recevoir ouverte", '=IF(Dettes!$K$2>0,"A surveiller","OK")'),
]
for i, (label, formula) in enumerate(alerts, start=3):
    ws_score[f"D{i}"] = label
    ws_score[f"E{i}"] = formula
ws_score["G2"] = "Categories en depassement"
ws_score["H2"] = "Budget"
ws_score["I2"] = "Reel"
ws_score["J2"] = "%"
ws_score["K2"] = "Alerte"
style_header(ws_score[2][6:11])
for idx in range(3, CATEGORY_SLOT_COUNT + 3):
    ws_score[f"G{idx}"] = f"=Categories!A{idx}"
    ws_score[f"H{idx}"] = f'=SUMIFS(BudgetMensuel[Budget prevu],BudgetMensuel[Mois],$B$2,BudgetMensuel[Categorie],G{idx})'
    ws_score[f"I{idx}"] = f'=-SUMIFS(Transactions[Montant],Transactions[Mois],$B$2,Transactions[Categorie],G{idx})'
    ws_score[f"J{idx}"] = f'=IF(H{idx}=0,IF(I{idx}>0,1,0),I{idx}/H{idx}-1)'
    ws_score[f"K{idx}"] = f'=IF(J{idx}>0.2,"ALERTE >20%",IF(J{idx}>0,"A surveiller","OK"))'
    euro(ws_score[f"H{idx}"])
    euro(ws_score[f"I{idx}"])
    percent(ws_score[f"J{idx}"])
set_widths(ws_score, {"A": 26, "B": 14, "D": 28, "E": 14, "G": 24, "H": 12, "I": 12, "J": 10, "K": 14})
ws_score.conditional_formatting.add(f"E3:E{2 + len(alerts)}", FormulaRule(formula=['$E3="ALERTE"'], fill=PatternFill("solid", fgColor="FCA5A5")))
ws_score.conditional_formatting.add(f"K3:K{2 + CATEGORY_SLOT_COUNT}", FormulaRule(formula=['LEFT($K3,6)="ALERTE"'], fill=PatternFill("solid", fgColor="FCA5A5")))

# Period analysis
setup_sheet(ws_period, "Analyse mensuelle, trimestrielle et annuelle")
period_headers = ["Periode", "Revenus", "Depenses", "Cashflow", "Taux epargne", "Dettes a recevoir", "Investissements", "Maison"]
ws_period.append(period_headers)
style_header(ws_period[2])
analysis_months = [f"2026-{m:02d}" for m in range(1, 13)]
for i, m in enumerate(analysis_months, start=3):
    ws_period.append([
        m,
        f'=SUMIFS(Transactions[Montant],Transactions[Mois],A{i},Transactions[Type],"Revenu")',
        f'=-SUMIFS(Transactions[Montant],Transactions[Mois],A{i},Transactions[Type],"Depense")',
        f"=B{i}-C{i}",
        f'=IF(B{i}=0,0,D{i}/B{i})',
        f'=-SUMIFS(Transactions[Montant],Transactions[Mois],A{i},Transactions[Categorie],"Dettes")',
        f'=-SUMIFS(Transactions[Montant],Transactions[Mois],A{i},Transactions[Categorie],"Investissement")',
        f'=-SUMIFS(Transactions[Montant],Transactions[Mois],A{i},Transactions[Categorie],"MaisonDZ(construction)")',
    ])
for row in ws_period.iter_rows(min_row=3, max_row=14, min_col=2, max_col=8):
    for c in [row[0], row[1], row[2], row[4], row[5], row[6]]:
        euro(c)
    percent(row[3])
add_table(ws_period, "AnalyseMensuelle", "A2:H14")

ws_period["J2"] = "Trimestre"
ws_period["K2"] = "Revenus"
ws_period["L2"] = "Depenses"
ws_period["M2"] = "Cashflow"
ws_period["N2"] = "Taux epargne"
style_header(ws_period[2][9:14])
quarters = [("2026-T1", "T1"), ("2026-T2", "T2"), ("2026-T3", "T3"), ("2026-T4", "T4")]
for i, (label, q) in enumerate(quarters, start=3):
    ws_period[f"J{i}"] = label
    ws_period[f"K{i}"] = f'=SUMIFS(Transactions[Montant],Transactions[Annee],2026,Transactions[Trimestre],"{q}",Transactions[Type],"Revenu")'
    ws_period[f"L{i}"] = f'=-SUMIFS(Transactions[Montant],Transactions[Annee],2026,Transactions[Trimestre],"{q}",Transactions[Type],"Depense")'
    ws_period[f"M{i}"] = f"=K{i}-L{i}"
    ws_period[f"N{i}"] = f'=IF(K{i}=0,0,M{i}/K{i})'
    for c in "KLM":
        euro(ws_period[f"{c}{i}"])
    percent(ws_period[f"N{i}"])
add_table(ws_period, "AnalyseTrimestrielle", "J2:N6")

ws_period["J9"] = "Annee"
ws_period["K9"] = "Revenus"
ws_period["L9"] = "Depenses"
ws_period["M9"] = "Cashflow"
ws_period["N9"] = "Taux epargne"
style_header(ws_period[9][9:14])
for i, year in enumerate([2026, 2027], start=10):
    ws_period[f"J{i}"] = year
    ws_period[f"K{i}"] = f'=SUMIFS(Transactions[Montant],Transactions[Annee],J{i},Transactions[Type],"Revenu")'
    ws_period[f"L{i}"] = f'=-SUMIFS(Transactions[Montant],Transactions[Annee],J{i},Transactions[Type],"Depense")'
    ws_period[f"M{i}"] = f"=K{i}-L{i}"
    ws_period[f"N{i}"] = f'=IF(K{i}=0,0,M{i}/K{i})'
    for c in "KLM":
        euro(ws_period[f"{c}{i}"])
    percent(ws_period[f"N{i}"])
add_table(ws_period, "AnalyseAnnuelle", "J9:N11")
set_widths(ws_period, {"A": 12, "B": 12, "C": 12, "D": 12, "E": 12, "F": 17, "G": 16, "H": 12, "J": 12, "K": 12, "L": 12, "M": 12, "N": 12})

period_line = LineChart()
period_line.title = "Cashflow mensuel"
period_line.y_axis.title = "EUR"
period_line_data = Reference(ws_period, min_col=2, max_col=4, min_row=2, max_row=14)
period_line_cats = Reference(ws_period, min_col=1, min_row=3, max_row=14)
period_line.add_data(period_line_data, titles_from_data=True)
period_line.set_categories(period_line_cats)
period_line.height = 8
period_line.width = 16
ws_period.add_chart(period_line, "A17")

quarter_bar = BarChart()
quarter_bar.title = "Synthese trimestrielle"
quarter_data = Reference(ws_period, min_col=11, max_col=13, min_row=2, max_row=6)
quarter_cats = Reference(ws_period, min_col=10, min_row=3, max_row=6)
quarter_bar.add_data(quarter_data, titles_from_data=True)
quarter_bar.set_categories(quarter_cats)
quarter_bar.height = 8
quarter_bar.width = 16
ws_period.add_chart(quarter_bar, "J17")

# Import CSV
setup_sheet(ws_import, "Import CSV / saisie en masse")
import_headers = ["Date", "Montant", "Type", "Categorie", "Compte", "Commentaire"]
ws_import.append(import_headers)
style_header(ws_import[2])
samples = [
    [date(2026, 5, 5), -8.81, "Depense", "Depenses personnelles", "BNP", "OpenAI"],
    [date(2026, 5, 1), 2487.77, "Revenu", "Salaire", "BNP", "Salaire"],
]
for s in samples:
    ws_import.append(s)
for row in range(5, 105):
    ws_import.append([None, None, None, None, None, None])
for row in ws_import.iter_rows(min_row=3, max_row=104, min_col=1, max_col=6):
    row[0].number_format = "dd/mm/yyyy"
    euro(row[1])
add_table(ws_import, "ImportCSV", "A2:F104")
set_widths(ws_import, {"A": 12, "B": 12, "C": 12, "D": 24, "E": 12, "F": 34})
ws_import["H2"] = "Format CSV attendu"
ws_import["H3"] = "Date;Montant;Type;Categorie;Compte;Commentaire"
ws_import["H4"] = "Montant negatif = depense, positif = revenu."
ws_import["H5"] = "Copier/coller les lignes dans Transactions pour les integrer au dashboard."

# Export public
setup_sheet(ws_export, "Export public anonymise")
export_headers = ["Date", "Mois", "Montant", "Type", "Categorie", "Commentaire anonymise"]
ws_export.append(export_headers)
style_header(ws_export[2])
for i in range(3, TRANSACTION_CAPACITY + 3):
    tx_row = i - 1
    ws_export.append([
        f'=IF(Transactions!A{tx_row}="","",Transactions!A{tx_row})',
        f'=IF(Transactions!B{tx_row}="","",Transactions!B{tx_row})',
        f'=IF(Transactions!E{tx_row}="","",Transactions!E{tx_row})',
        f'=IF(Transactions!F{tx_row}="","",Transactions!F{tx_row})',
        f'=IF(Transactions!G{tx_row}="","",Transactions!G{tx_row})',
        '=IF(A3="","","Transaction anonymisee")' if i == 3 else f'=IF(A{i}="","","Transaction anonymisee")',
    ])
for row in ws_export.iter_rows(min_row=3, max_row=TRANSACTION_CAPACITY + 2, min_col=1, max_col=6):
    row[0].number_format = "dd/mm/yyyy"
    euro(row[2])
add_table(ws_export, "ExportPublic", f"A2:F{TRANSACTION_CAPACITY + 2}")
set_widths(ws_export, {"A": 12, "B": 10, "C": 12, "D": 12, "E": 24, "F": 26})
ws_export["H2"] = "Protection des donnees"
ws_export["H3"] = "Cette feuille retire le compte et les commentaires reels."
ws_export["H4"] = "Avant publication: copier cette feuille dans un nouveau fichier puis coller en valeurs."

# README
setup_sheet(ws_readme, "Mode d'emploi")
readme_lines = [
    ("A3", "1. Utilise Saisie pour ajouter vite une transaction: montant positif, puis Type Depense/Revenu. La colonne Montant transaction gere le signe."),
    ("A4", "2. Transactions contient les donnees initiales, puis les lignes de Saisie, puis les Recurrences. Les analyses lisent cette feuille."),
    ("A5", "3. Categories est la source des categories et comptes. Ajoute une ligne la-bas pour la retrouver dans les menus et les analyses."),
    ("A6", "4. Renseigner les budgets prevus dans les grilles de Budget mensuel. Budget data alimente ensuite les calculs automatiquement."),
    ("A7", "5. Recurrences permet d'activer des paiements mensuels; Actif=Oui les genere seulement jusqu'au mois courant."),
    ("A8", "6. Previsions 12 mois affiche janvier a decembre; janvier, fevrier et mars sont a zero par defaut."),
    ("A9", "7. Scoring Alertes regroupe score discipline, score epargne, score cashflow et alertes >20%."),
    ("A10", "8. Dashboard mensuel permet de choisir le mois en B2; Dashboard total agrege toutes les transactions."),
    ("A11", "9. Comptes montre les entrees, sorties et nets par compte pour le mois choisi et au total."),
    ("A12", "10. Analyse periodes donne les vues mensuelle, trimestrielle et annuelle."),
    ("A13", "11. Projet MaisonDZ suit l'objectif 1100 EUR/mois pendant 10 mois, soit 11000 EUR. MaisonFR reste une categorie simple sans projet."),
    ("A14", "12. Dettes permet de suivre les montants a recevoir ou a payer et leur statut."),
    ("A15", "13. Import CSV donne le format de saisie en masse: Date;Montant;Type;Categorie;Compte;Commentaire."),
    ("A16", "14. Export_Public sert a publier une version anonymisee sans comptes ni commentaires personnels."),
]
for cell, txt in readme_lines:
    ws_readme[cell] = txt
    ws_readme[cell].alignment = Alignment(wrap_text=True, vertical="top")
set_widths(ws_readme, {"A": 120})

# Global styling
apply_light_borders(wb)

for ws in [ws_input, ws_recurring, ws_tx, ws_budget_grid, ws_budget, ws_debts, ws_import, ws_score]:
    ws.protection.sheet = True
    ws.protection.enable()
    # Keep cells editable enough for day-to-day use.
    for row in ws.iter_rows():
        for cell in row:
            protection = copy(cell.protection)
            protection.locked = False
            cell.protection = protection

ws_params.sheet_state = "visible"
ws_budget.sheet_state = "hidden"

try:
    wb.save(OUTPUT_FILE)
    saved_file = OUTPUT_FILE
except PermissionError:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved_file = OUTPUT_FILE.with_name(f"{OUTPUT_FILE.stem}_{stamp}{OUTPUT_FILE.suffix}")
    wb.save(saved_file)

print(saved_file.resolve())
