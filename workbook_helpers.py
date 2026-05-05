from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.table import Table, TableStyleInfo


def month_key(d):
    return f"{d.year}-{d.month:02d}"


def setup_sheet(ws, title=None):
    ws.sheet_view.showGridLines = False
    if title:
        ws["A1"] = title
        ws["A1"].font = Font(size=18, bold=True, color="1F2937")


def style_header(row):
    fill = PatternFill("solid", fgColor="1F2937")
    font = Font(color="FFFFFF", bold=True)
    for cell in row:
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center")


def add_table(ws, name, ref):
    tab = Table(displayName=name, ref=ref)
    tab.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    ws.add_table(tab)


def set_widths(ws, widths):
    for col, width in widths.items():
        ws.column_dimensions[col].width = width


def euro(cell):
    cell.number_format = '#,##0.00 "EUR"'


def percent(cell):
    cell.number_format = "0.0%"


def apply_light_borders(wb):
    thin = Side(style="thin", color="E5E7EB")
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                cell.border = Border(bottom=thin)
                cell.alignment = Alignment(vertical="center", wrap_text=False)
        ws.freeze_panes = ws.freeze_panes or "A2"
