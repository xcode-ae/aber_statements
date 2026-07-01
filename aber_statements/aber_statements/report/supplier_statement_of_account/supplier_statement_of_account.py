import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
    if not filters:
        filters = {}
    if not filters.get("company"):
        frappe.throw(_("Please select a Company"))
    if not filters.get("party"):
        frappe.throw(_("Please select a Supplier"))

    columns = get_columns()
    data = get_data(filters)

    currency = frappe.get_cached_value("Company", filters.get("company"), "default_currency") or "AED"

    total_invoiced = sum(flt(r.get("debit",  0)) for r in data if r.get("row_type") == "transaction")
    total_paid     = sum(flt(r.get("credit", 0)) for r in data if r.get("row_type") == "transaction")
    outstanding    = total_invoiced - total_paid

    report_summary = [
        {"label": _("Total Purchase Invoices"), "value": total_invoiced, "datatype": "Currency", "currency": currency},
        {"label": _("Total Amount Paid"),       "value": total_paid,     "datatype": "Currency", "currency": currency},
        {"label": _("Outstanding"),             "value": outstanding,   "datatype": "Currency", "currency": currency,
         "indicator": "green" if outstanding <= 0 else "red"},
    ]

    return columns, data, None, None, report_summary


def get_columns():
    return [
        {"label": _("Date"),      "fieldname": "posting_date", "fieldtype": "Date",     "width": 90},
        {"label": _("Reference"), "fieldname": "voucher_no",   "fieldtype": "Data",     "width": 160},
        {"label": _("Type"),      "fieldname": "voucher_type", "fieldtype": "Data",     "width": 130},
        {"label": _("Details"),   "fieldname": "remarks",      "fieldtype": "Data",     "width": 200},
        {"label": _("Debit"),     "fieldname": "debit",        "fieldtype": "Currency", "width": 130},
        {"label": _("Credit"),    "fieldname": "credit",       "fieldtype": "Currency", "width": 130},
        {"label": _("Balance"),   "fieldname": "balance",      "fieldtype": "Currency", "width": 130},
    ]


def get_data(filters):
    party     = filters.get("party")
    company   = filters.get("company")
    from_date = filters.get("from_date")
    to_date   = filters.get("to_date")
    args = {"party": party, "company": company, "from_date": from_date, "to_date": to_date}

    invoices = frappe.db.sql("""
        SELECT posting_date, name AS voucher_no, remarks,
               grand_total AS amount, 'Purchase Invoice' AS voucher_type
        FROM `tabPurchase Invoice`
        WHERE supplier = %(party)s AND company = %(company)s
          AND posting_date BETWEEN %(from_date)s AND %(to_date)s
          AND docstatus = 1
    """, args, as_dict=True)

    payments = frappe.db.sql("""
        SELECT posting_date, name AS voucher_no, remarks,
               paid_amount AS amount, 'Payment Entry' AS voucher_type
        FROM `tabPayment Entry`
        WHERE party_type = 'Supplier' AND party = %(party)s
          AND company = %(company)s
          AND posting_date BETWEEN %(from_date)s AND %(to_date)s
          AND docstatus = 1
    """, args, as_dict=True)

    all_rows = list(invoices) + list(payments)
    all_rows.sort(key=lambda r: (str(r.posting_date), r.voucher_no))

    data = []
    running_balance = 0
    for row in all_rows:
        if row.voucher_type == 'Purchase Invoice':
            debit  = flt(row.amount)
            credit = 0
        else:
            debit  = 0
            credit = flt(row.amount)
        running_balance = running_balance + debit - credit
        data.append({
            "posting_date": row.posting_date,
            "voucher_no":   row.voucher_no,
            "voucher_type": row.voucher_type,
            "remarks":      row.remarks or "",
            "debit":        debit,
            "credit":       credit,
            "balance":      running_balance,
            "row_type":     "transaction",
        })
    return data


@frappe.whitelist()
def get_print_html(filters):
    import json
    if isinstance(filters, str):
        filters = json.loads(filters)
    filters = frappe._dict(filters)

    columns, data, *_ = execute(filters)

    currency = frappe.get_cached_value("Company", filters.get("company"), "default_currency") or "AED"

    total_invoiced = sum(flt(r.get("debit",  0)) for r in data if r.get("row_type") == "transaction")
    total_paid     = sum(flt(r.get("credit", 0)) for r in data if r.get("row_type") == "transaction")
    outstanding    = total_invoiced - total_paid

    html = frappe.render_template(
        "aber_statements/aber_statements/report/supplier_statement_of_account/supplier_statement_of_account.html",
        {
            "data": data,
            "columns": columns,
            "filters": filters,
            "report_name": "Supplier Statement of Account",
            "currency": currency,
            "total_invoiced": total_invoiced,
            "total_paid": total_paid,
            "outstanding": outstanding,
        },
    )
    return html
