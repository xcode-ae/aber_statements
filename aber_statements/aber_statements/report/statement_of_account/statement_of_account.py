import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
    if not filters:
        filters = {}
    if not filters.get("company"):
        frappe.throw(_("Please select a Company"))
    if not filters.get("party"):
        frappe.throw(_("Please select a Customer"))

    columns = get_columns()
    data = get_data(filters)

    currency = frappe.get_cached_value("Company", filters.get("company"), "default_currency") or "AED"
    party    = filters.get("party")
    company  = filters.get("company")

    total_invoiced  = sum(flt(r.get("debit",  0)) for r in data if r.get("row_type") == "transaction")
    total_received  = sum(flt(r.get("credit", 0)) for r in data if r.get("row_type") == "transaction")
    balance_not_pay = total_invoiced - total_received

    so_total = 0
    if filters.get("sales_order"):
        so_total = flt(frappe.db.get_value("Sales Order", filters["sales_order"], "grand_total"))

    not_yet_invoiced = so_total - total_invoiced

    report_summary = [
        {"label": _("Total Project Amount"), "value": so_total,          "datatype": "Currency", "currency": currency},
        {"label": _("Total Invoiced"),       "value": total_invoiced,     "datatype": "Currency", "currency": currency},
        {"label": _("Total Received"),       "value": total_received,     "datatype": "Currency", "currency": currency},
        {"label": _("Balance Not Pay"),      "value": balance_not_pay,   "datatype": "Currency", "currency": currency,
         "indicator": "green" if balance_not_pay <= 0 else "red"},
        {"label": _("Not Yet Invoiced"),     "value": not_yet_invoiced,  "datatype": "Currency", "currency": currency,
         "indicator": "green" if not_yet_invoiced <= 0 else "orange"},
    ]

    return columns, data, None, None, report_summary


def get_columns():
    return [
        {"label": _("Date"),      "fieldname": "posting_date", "fieldtype": "Date",     "width": 90},
        {"label": _("Reference"), "fieldname": "voucher_no",   "fieldtype": "Data",     "width": 160},
        {"label": _("Type"),      "fieldname": "voucher_type", "fieldtype": "Data",     "width": 120},
        {"label": _("Details"),   "fieldname": "remarks",      "fieldtype": "Data",     "width": 200},
        {"label": _("Debit"),     "fieldname": "debit",        "fieldtype": "Currency", "width": 130},
        {"label": _("Credit"),    "fieldname": "credit",       "fieldtype": "Currency", "width": 130},
        {"label": _("Balance"),   "fieldname": "balance",      "fieldtype": "Currency", "width": 130},
    ]


def get_data(filters):
    party       = filters.get("party")
    company     = filters.get("company")
    from_date   = filters.get("from_date")
    to_date     = filters.get("to_date")
    sales_order = filters.get("sales_order")
    args = {"party": party, "company": company, "from_date": from_date, "to_date": to_date}

    if sales_order:
        args["sales_order"] = sales_order
        invoices = frappe.db.sql("""
            SELECT DISTINCT si.posting_date, si.name AS voucher_no, si.remarks,
                   si.grand_total AS amount, 'Sales Invoice' AS voucher_type
            FROM `tabSales Invoice` si
            INNER JOIN `tabSales Invoice Item` sii ON sii.parent = si.name
            WHERE sii.sales_order = %(sales_order)s
              AND si.customer = %(party)s AND si.company = %(company)s
              AND si.docstatus = 1
            ORDER BY si.posting_date, si.name
        """, args, as_dict=True)

        payments = frappe.db.sql("""
            SELECT DISTINCT pe.posting_date, pe.name AS voucher_no, pe.remarks,
                   pe.paid_amount AS amount, 'Payment Entry' AS voucher_type
            FROM `tabPayment Entry` pe
            INNER JOIN `tabPayment Entry Reference` per ON per.parent = pe.name
            INNER JOIN `tabSales Invoice Item` sii ON sii.parent = per.reference_name
            WHERE per.reference_doctype = 'Sales Invoice'
              AND sii.sales_order = %(sales_order)s
              AND pe.party_type = 'Customer' AND pe.party = %(party)s
              AND pe.company = %(company)s AND pe.docstatus = 1
            ORDER BY pe.posting_date, pe.name
        """, args, as_dict=True)
    else:
        invoices = frappe.db.sql("""
            SELECT posting_date, name AS voucher_no, remarks,
                   grand_total AS amount, 'Sales Invoice' AS voucher_type
            FROM `tabSales Invoice`
            WHERE customer = %(party)s AND company = %(company)s
              AND posting_date BETWEEN %(from_date)s AND %(to_date)s
              AND docstatus = 1
        """, args, as_dict=True)

        payments = frappe.db.sql("""
            SELECT posting_date, name AS voucher_no, remarks,
                   paid_amount AS amount, 'Payment Entry' AS voucher_type
            FROM `tabPayment Entry`
            WHERE party_type = 'Customer' AND party = %(party)s
              AND company = %(company)s
              AND posting_date BETWEEN %(from_date)s AND %(to_date)s
              AND docstatus = 1
        """, args, as_dict=True)

    all_rows = list(invoices) + list(payments)
    all_rows.sort(key=lambda r: (str(r.posting_date), r.voucher_no))

    data = []
    running_balance = 0
    for row in all_rows:
        if row.voucher_type == 'Sales Invoice':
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
def get_customer_sales_orders(doctype, txt, searchfield, start, page_len, filters):
    customer = (filters or {}).get("customer") or ""
    return frappe.db.sql("""
        SELECT name, name
        FROM `tabSales Order`
        WHERE customer = %(customer)s
          AND docstatus = 1
          AND name LIKE %(txt)s
        ORDER BY name
        LIMIT %(page_len)s OFFSET %(start)s
    """, {"customer": customer, "txt": "%" + txt + "%", "page_len": page_len, "start": start})


@frappe.whitelist()
def get_print_html(filters):
    import json
    if isinstance(filters, str):
        filters = json.loads(filters)
    filters = frappe._dict(filters)

    columns, data, *_ = execute(filters)

    currency = frappe.get_cached_value("Company", filters.get("company"), "default_currency") or "AED"

    total_invoiced  = sum(flt(r.get("debit",  0)) for r in data if r.get("row_type") == "transaction")
    total_received  = sum(flt(r.get("credit", 0)) for r in data if r.get("row_type") == "transaction")
    balance_not_pay = total_invoiced - total_received

    so_total = 0
    if filters.get("sales_order"):
        so_total = flt(frappe.db.get_value("Sales Order", filters["sales_order"], "grand_total"))

    not_yet_invoiced = so_total - total_invoiced

    html = frappe.render_template(
        "aber_statements/aber_statements/report/statement_of_account/statement_of_account.html",
        {
            "data": data,
            "columns": columns,
            "filters": filters,
            "report_name": "Statement of Account",
            "currency": currency,
            "so_total": so_total,
            "total_invoiced": total_invoiced,
            "total_received": total_received,
            "balance_not_pay": balance_not_pay,
            "not_yet_invoiced": not_yet_invoiced,
        },
    )
    return html
