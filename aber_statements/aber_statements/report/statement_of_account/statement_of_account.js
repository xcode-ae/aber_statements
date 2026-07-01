frappe.query_reports["Statement of Account"] = {
    filters: [
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            reqd: 1,
            default: frappe.defaults.get_user_default("Company"),
        },
        {
            fieldname: "party",
            label: __("Customer"),
            fieldtype: "Link",
            options: "Customer",
            reqd: 1,
            get_query: function () {
                return { doctype: "Customer" };
            },
        },
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            reqd: 1,
            default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            reqd: 1,
            default: frappe.datetime.get_today(),
        },
        {
            fieldname: "sales_order",
            label: __("Sales Order"),
            fieldtype: "Link",
            options: "Sales Order",
            get_query: function () {
                const customer = frappe.query_report.get_filter_value("party");
                return {
                    filters: { customer: customer, docstatus: 1 }
                };
            },
        },
    ],

    onload: function (report) {
        report.page.add_inner_button(__("Print Statement"), function () {
            const filters = frappe.query_report.get_filter_values();
            frappe.call({
                method: "aber_statements.aber_statements.report.statement_of_account.statement_of_account.get_print_html",
                args: { filters: filters },
                callback: function (r) {
                    if (r.message) {
                        const w = window.open("", "_blank");
                        w.document.write(r.message);
                        w.document.write('<br><button onclick="window.print()" style="padding:8px 20px;font-size:14px;">Print</button>');
                        w.document.close();
                    }
                }
            });
        });
    },

    formatter: function (value, row, column, data, default_formatter) {
        if (column.fieldname === "voucher_no" && data && data.voucher_type && value) {
            const slug = data.voucher_type.toLowerCase().replace(/ /g, "-");
            return `<a href="/app/${slug}/${encodeURIComponent(value)}" target="_blank">${value}</a>`;
        }
        return default_formatter(value, row, column, data);
    },
};
