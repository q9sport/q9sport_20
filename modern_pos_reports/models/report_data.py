import io
from collections import defaultdict
from datetime import datetime, time, timedelta

import xlsxwriter

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class PosSalesPerformanceReport(models.TransientModel):
    _name = "pos.sales.performance.report"
    _description = "Q9 POS Sales and Performance Report"

    # =========================================================
    # DATE RANGE AND DOMAIN
    # =========================================================

    @api.model
    def _get_domain(self, filters=None):
        filters = filters or {}

        date_from = (
            filters.get("date_from")
            or fields.Date.context_today(self).isoformat()
        )
        date_to = filters.get("date_to") or date_from

        try:
            start_date = fields.Date.from_string(date_from)
            end_date = fields.Date.from_string(date_to)
        except (TypeError, ValueError):
            raise UserError(_("Please select a valid date range."))

        if not start_date or not end_date:
            raise UserError(_("Please select both report dates."))

        if end_date < start_date:
            raise UserError(
                _("The end date cannot be earlier than the start date.")
            )

        start_dt = datetime.combine(start_date, time.min)
        end_dt = datetime.combine(
            end_date + timedelta(days=1),
            time.min,
        )

        domain = [
            (
                "date_order",
                ">=",
                fields.Datetime.to_string(start_dt),
            ),
            (
                "date_order",
                "<",
                fields.Datetime.to_string(end_dt),
            ),
            ("state", "in", ["paid", "done", "invoiced"]),
        ]

        if filters.get("config_id"):
            domain.append((
                "config_id",
                "=",
                int(filters["config_id"]),
            ))

        if filters.get("salesman_id"):
            domain.append((
                "user_id",
                "=",
                int(filters["salesman_id"]),
            ))

        if (
            filters.get("delivery_man_id")
            and "delivery_employee_id" in self.env["pos.order"]._fields
        ):
            domain.append((
                "delivery_employee_id",
                "=",
                int(filters["delivery_man_id"]),
            ))

        return domain, start_date, end_date

    # =========================================================
    # FILTER OPTIONS
    # =========================================================

    @api.model
    def get_filter_options(self):
        Config = self.env["pos.config"].sudo()
        Users = self.env["res.users"].sudo()
        Employee = self.env["hr.employee"].sudo()

        configs = Config.search_read(
            [],
            ["name"],
            order="name",
        )

        users = Users.search_read(
            [
                ("share", "=", False),
                ("active", "=", True),
            ],
            ["name"],
            order="name",
        )

        employees = []

        if "is_delivery_driver" in Employee._fields:
            employees = Employee.search_read(
                [("is_delivery_driver", "=", True)],
                ["name"],
                order="name",
            )

        return {
            "configs": configs,
            "salesmen": users,
            "delivery_men": employees,
        }

    # =========================================================
    # DASHBOARD DATA
    # =========================================================

    @api.model
    def get_dashboard_data(self, filters=None):
        domain, date_from, date_to = self._get_domain(filters)

        PosOrder = self.env["pos.order"].sudo()

        orders = PosOrder.search(
            domain,
            order="date_order asc, id asc",
        )

        currency = (
            orders[:1].config_id.currency_id
            or self.env.company.currency_id
        )

        currency_symbol = currency.symbol or currency.name
        currency_position = currency.position

        def money(value):
            value = currency.round(value or 0.0)
            formatted = f"{value:,.2f}"

            if currency_position == "after":
                return f"{formatted} {currency_symbol}"

            return f"{currency_symbol} {formatted}"

        def local_datetime(value):
            if not value:
                return False

            return fields.Datetime.context_timestamp(
                self,
                value,
            )

        # -----------------------------------------------------
        # DATE SERIES
        # -----------------------------------------------------

        date_keys = []
        current_date = date_from

        while current_date <= date_to:
            date_keys.append(current_date.isoformat())
            current_date += timedelta(days=1)

        daily = defaultdict(
            lambda: {
                "sales": 0.0,
                "transactions": 0,
                "qty": 0.0,
            }
        )

        daily_salesmen = defaultdict(
            lambda: defaultdict(float)
        )

        daily_branches = defaultdict(
            lambda: defaultdict(float)
        )

        # -----------------------------------------------------
        # MAIN AGGREGATIONS
        # -----------------------------------------------------

        payments = defaultdict(
            lambda: {
                "qty": 0,
                "amount": 0.0,
            }
        )

        credit_accounts = defaultdict(
            lambda: {
                "qty": 0,
                "amount": 0.0,
            }
        )

        items = defaultdict(
            lambda: {
                "qty": 0.0,
                "amount": 0.0,
                "code": "",
                "name": "",
            }
        )

        returns = defaultdict(
            lambda: {
                "qty": 0.0,
                "amount": 0.0,
                "code": "",
                "name": "",
            }
        )

        # One row per salesman per POS config.
        salesman = defaultdict(
            lambda: {
                "transactions": 0,
                "sales": 0.0,
                "last_sale": False,
                "name": "",
                "user_id": 0,
                "config_name": "",
                "config_id": 0,
            }
        )

        # Overall salesman totals across all POS configs.
        salesman_totals = defaultdict(
            lambda: {
                "transactions": 0,
                "sales": 0.0,
                "last_sale": False,
                "name": "",
                "user_id": 0,
                "configs": set(),
            }
        )

        delivery = defaultdict(
            lambda: {
                "deliveries": 0,
                "sales": 0.0,
                "name": "",
            }
        )

        branches = defaultdict(
            lambda: {
                "transactions": 0,
                "sales": 0.0,
                "qty": 0.0,
                "name": "",
                "config_id": 0,
            }
        )

        hourly = defaultdict(
            lambda: {
                "transactions": 0,
                "qty": 0.0,
                "sales": 0.0,
            }
        )

        hourly_channel = defaultdict(
            lambda: defaultdict(
                lambda: {
                    "transactions": 0,
                    "qty": 0.0,
                    "sales": 0.0,
                }
            )
        )

        customers = defaultdict(
            lambda: {
                "name": "",
                "orders": 0,
                "sales": 0.0,
                "last_order": False,
            }
        )

        complimentary_qty = 0.0
        all_qty = 0.0

        # -----------------------------------------------------
        # PROCESS ORDERS
        # -----------------------------------------------------

        for order in orders:

            order_total = order.amount_total or 0.0

            local_order_date = local_datetime(order.date_order)

            if local_order_date:
                day_key = local_order_date.date().isoformat()
                hour = local_order_date.hour
            else:
                day_key = date_from.isoformat()
                hour = 0

            hour_key = f"{hour:02d}:00"

            user = order.user_id
            config = order.config_id

            config_id = config.id if config else 0
            config_name = config.name if config else _("POS")

            # Daily sales.
            daily[day_key]["sales"] += order_total
            daily[day_key]["transactions"] += 1

            # Branch performance.
            branch_key = config_id or 0

            branches[branch_key]["transactions"] += 1
            branches[branch_key]["sales"] += order_total
            branches[branch_key]["name"] = config_name
            branches[branch_key]["config_id"] = config_id

            daily_branches[day_key][branch_key] += order_total

            # Salesman performance.
            if user:
                salesman_key = (
                    user.id,
                    config_id,
                )

                salesman[salesman_key]["transactions"] += 1
                salesman[salesman_key]["sales"] += order_total
                salesman[salesman_key]["name"] = user.name
                salesman[salesman_key]["user_id"] = user.id
                salesman[salesman_key]["config_id"] = config_id
                salesman[salesman_key]["config_name"] = config_name

                salesman[salesman_key]["last_sale"] = (
                    fields.Datetime.to_string(order.date_order)
                    if order.date_order else False
                )

                salesman_totals[user.id]["transactions"] += 1
                salesman_totals[user.id]["sales"] += order_total
                salesman_totals[user.id]["name"] = user.name
                salesman_totals[user.id]["user_id"] = user.id
                salesman_totals[user.id]["configs"].add(config_name)

                salesman_totals[user.id]["last_sale"] = (
                    fields.Datetime.to_string(order.date_order)
                    if order.date_order else False
                )

                daily_salesmen[day_key][user.id] += order_total

            # Customer analytics.
            partner = order.partner_id

            if partner:
                customer = customers[partner.id]

                customer["name"] = partner.display_name
                customer["orders"] += 1
                customer["sales"] += order_total

                customer["last_order"] = (
                    fields.Datetime.to_string(order.date_order)
                    if order.date_order else False
                )

            # Payment methods.
            for payment in order.payment_ids:
                method_name = (
                    payment.payment_method_id.name
                    or _("Other")
                )

                payments[method_name]["qty"] += 1
                payments[method_name]["amount"] += payment.amount

                if "credit" in method_name.lower():
                    partner = order.partner_id

                    account_key = (
                        partner.ref
                        or partner.name
                        or _("Unassigned")
                    ) if partner else _("Unassigned")

                    credit_accounts[account_key]["qty"] += 1
                    credit_accounts[account_key]["amount"] += payment.amount

            # Hourly performance.
            order_qty = sum(
                abs(line.qty or 0.0)
                for line in order.lines
            )

            hourly[hour_key]["transactions"] += 1
            hourly[hour_key]["qty"] += order_qty
            hourly[hour_key]["sales"] += order_total

            hourly_channel[config_name][hour_key]["transactions"] += 1
            hourly_channel[config_name][hour_key]["qty"] += order_qty
            hourly_channel[config_name][hour_key]["sales"] += order_total

            # Delivery performance.
            if (
                "delivery_employee_id" in order._fields
                and order.delivery_employee_id
            ):
                employee = order.delivery_employee_id

                delivery[employee.id]["deliveries"] += 1
                delivery[employee.id]["sales"] += order_total
                delivery[employee.id]["name"] = employee.name

            # Product lines.
            for line in order.lines:
                qty = line.qty or 0.0
                amount = line.price_subtotal_incl or 0.0

                product = line.product_id

                if not product:
                    continue

                code = (
                    product.default_code
                    or product.barcode
                    or "—"
                )

                name = product.display_name

                all_qty += abs(qty)

                if abs(amount) < 0.00001:
                    complimentary_qty += abs(qty)

                if qty < 0 or amount < 0:
                    returns[product.id]["qty"] += abs(qty)
                    returns[product.id]["amount"] += abs(amount)
                    returns[product.id]["code"] = code
                    returns[product.id]["name"] = name
                else:
                    items[product.id]["qty"] += qty
                    items[product.id]["amount"] += amount
                    items[product.id]["code"] = code
                    items[product.id]["name"] = name

                daily[day_key]["qty"] += abs(qty)
                branches[branch_key]["qty"] += abs(qty)

        # -----------------------------------------------------
        # GENERIC ROW CONVERTER
        # -----------------------------------------------------

        def rows(source, limit=None):
            result = []

            for key, value in source.items():
                row = dict(value)
                row["id"] = key
                result.append(row)

            result.sort(
                key=lambda row: row.get(
                    "amount",
                    row.get("sales", row.get("deliveries", 0)),
                ),
                reverse=True,
            )

            return result[:limit] if limit else result

        # -----------------------------------------------------
        # PAYMENT ROWS
        # -----------------------------------------------------

        payment_rows = [
            {
                "method": key,
                "qty": val["qty"],
                "amount": val["amount"],
                "amount_label": money(val["amount"]),
            }
            for key, val in sorted(payments.items())
        ]

        credit_rows = [
            {
                "account": key,
                "qty": val["qty"],
                "amount": val["amount"],
                "amount_label": money(val["amount"]),
            }
            for key, val in sorted(credit_accounts.items())
        ]

        # -----------------------------------------------------
        # ITEMS AND RETURNS
        # -----------------------------------------------------

        item_rows = rows(items)

        for row in item_rows:
            row["amount_label"] = money(row["amount"])
            row["avg_price"] = (
                row["amount"] / row["qty"]
                if row["qty"] else 0.0
            )

        return_rows = rows(returns)

        for row in return_rows:
            row["amount_label"] = money(row["amount"])

        # -----------------------------------------------------
        # SALESMAN ROWS BY BRANCH
        # -----------------------------------------------------

        salesman_rows = []

        for key, val in salesman.items():
            user_id, config_id = key

            salesman_rows.append({
                "key": f"{user_id}_{config_id}",
                "id": user_id,
                "user_id": user_id,
                "config_id": config_id,
                "config_name": val["config_name"],
                "name": val["name"],
                "transactions": val["transactions"],
                "sales": val["sales"],
                "sales_label": money(val["sales"]),
                "avg_sale": (
                    val["sales"] / val["transactions"]
                    if val["transactions"] else 0.0
                ),
                "last_sale": val["last_sale"] or "—",
            })

        salesman_rows.sort(
            key=lambda row: row["sales"],
            reverse=True,
        )

        # -----------------------------------------------------
        # OVERALL SALESMAN TOTALS
        # -----------------------------------------------------

        salesman_total_rows = []

        for user_id, val in salesman_totals.items():
            salesman_total_rows.append({
                "id": user_id,
                "user_id": user_id,
                "name": val["name"],
                "transactions": val["transactions"],
                "sales": val["sales"],
                "sales_label": money(val["sales"]),
                "avg_sale": (
                    val["sales"] / val["transactions"]
                    if val["transactions"] else 0.0
                ),
                "last_sale": val["last_sale"] or "—",
                "branches": ", ".join(sorted(val["configs"])),
            })

        salesman_total_rows.sort(
            key=lambda row: row["sales"],
            reverse=True,
        )

        best_salesman = (
            salesman_total_rows[0]
            if salesman_total_rows else {
                "id": False,
                "name": _("No Salesman"),
                "sales": 0.0,
                "sales_label": money(0),
                "transactions": 0,
                "avg_sale": 0.0,
            }
        )

        # -----------------------------------------------------
        # DELIVERY ROWS
        # -----------------------------------------------------

        delivery_rows = [
            {
                "id": key,
                "name": val["name"],
                "deliveries": val["deliveries"],
                "sales": val["sales"],
                "sales_label": money(val["sales"]),
            }
            for key, val in delivery.items()
        ]

        delivery_rows.sort(
            key=lambda row: row["sales"],
            reverse=True,
        )

        # -----------------------------------------------------
        # BRANCH ROWS
        # -----------------------------------------------------

        branch_rows = []

        for key, val in branches.items():
            branch_rows.append({
                "id": key,
                "config_id": val["config_id"],
                "name": val["name"],
                "transactions": val["transactions"],
                "sales": val["sales"],
                "sales_label": money(val["sales"]),
                "qty": val["qty"],
            })

        branch_rows.sort(
            key=lambda row: row["sales"],
            reverse=True,
        )

        # -----------------------------------------------------
        # DAILY SALES TREND
        # -----------------------------------------------------

        daily_rows = []

        for day_key in date_keys:
            val = daily[day_key]

            daily_rows.append({
                "date": day_key,
                "label": day_key[5:],
                "sales": val["sales"],
                "sales_label": money(val["sales"]),
                "transactions": val["transactions"],
                "qty": val["qty"],
            })

        # -----------------------------------------------------
        # SALESMAN LINE SERIES
        # -----------------------------------------------------

        salesman_trends = []

        for salesman_row in salesman_total_rows[:5]:
            user_id = salesman_row["user_id"]

            values = [
                {
                    "date": day_key,
                    "sales": daily_salesmen[day_key].get(user_id, 0.0),
                }
                for day_key in date_keys
            ]

            salesman_trends.append({
                "id": user_id,
                "name": salesman_row["name"],
                "sales": salesman_row["sales"],
                "sales_label": salesman_row["sales_label"],
                "values": values,
            })

        # -----------------------------------------------------
        # BRANCH LINE SERIES
        # -----------------------------------------------------

        branch_trends = []

        for branch_row in branch_rows[:5]:
            branch_id = branch_row["config_id"]

            values = [
                {
                    "date": day_key,
                    "sales": daily_branches[day_key].get(
                        branch_id,
                        0.0,
                    ),
                }
                for day_key in date_keys
            ]

            branch_trends.append({
                "id": branch_id,
                "name": branch_row["name"],
                "sales": branch_row["sales"],
                "sales_label": branch_row["sales_label"],
                "values": values,
            })

        # -----------------------------------------------------
        # CUSTOMER ANALYTICS
        # -----------------------------------------------------

        customer_rows = []

        for customer_id, val in customers.items():
            customer_rows.append({
                "id": customer_id,
                "name": val["name"],
                "orders": val["orders"],
                "sales": val["sales"],
                "sales_label": money(val["sales"]),
                "avg_order": (
                    val["sales"] / val["orders"]
                    if val["orders"] else 0.0
                ),
                "avg_order_label": money(
                    val["sales"] / val["orders"]
                    if val["orders"] else 0.0
                ),
                "last_order": val["last_order"] or "—",
            })

        customer_rows.sort(
            key=lambda row: row["sales"],
            reverse=True,
        )

        top_customers = customer_rows[:10]

        # -----------------------------------------------------
        # HOURLY ROWS
        # -----------------------------------------------------

        hourly_rows = []

        for hour in range(24):
            label = f"{hour:02d}:00"
            val = hourly[label]

            hourly_rows.append({
                "hour": label,
                "transactions": val["transactions"],
                "qty": val["qty"],
                "sales": val["sales"],
                "sales_label": money(val["sales"]),
            })

        hourly_channel_rows = {}

        for channel, hours in hourly_channel.items():
            channel_rows = []

            for hour in range(24):
                label = f"{hour:02d}:00"
                val = hours[label]

                channel_rows.append({
                    "hour": label,
                    "transactions": val["transactions"],
                    "qty": val["qty"],
                    "sales": val["sales"],
                    "sales_label": money(val["sales"]),
                })

            hourly_channel_rows[channel] = channel_rows

        # -----------------------------------------------------
        # TOP ITEMS
        # -----------------------------------------------------

        top_items = sorted(
            item_rows,
            key=lambda row: row["qty"],
            reverse=True,
        )[:10]

        # -----------------------------------------------------
        # SUMMARY
        # -----------------------------------------------------

        total_sales = sum(orders.mapped("amount_total"))
        transactions = len(orders)

        unique_customers = len(customers)

        avg_sale = (
            total_sales / transactions
            if transactions else 0.0
        )

        returns_total = sum(
            row["amount"]
            for row in return_rows
        )

        result = {
            "filters": {
                "date_from": str(date_from),
                "date_to": str(date_to),
                "config_id": (filters or {}).get("config_id") or False,
                "salesman_id": (filters or {}).get("salesman_id") or False,
                "delivery_man_id": (
                    (filters or {}).get("delivery_man_id") or False
                ),
            },

            "currency": currency.name,
            "currency_symbol": currency_symbol,

            "summary": {
                "total_sales": total_sales,
                "total_sales_label": money(total_sales),
                "transactions": transactions,
                "customers": unique_customers,
                "avg_sale": avg_sale,
                "avg_sale_label": money(avg_sale),
                "items_qty": all_qty,
                "complimentary_qty": complimentary_qty,
                "returns_total": returns_total,
                "returns_total_label": money(returns_total),
                "best_salesman": best_salesman["name"],
                "best_salesman_sales": best_salesman["sales"],
                "best_salesman_sales_label": best_salesman["sales_label"],
            },

            "best_salesman": best_salesman,

            "payments": payment_rows,
            "credit_accounts": credit_rows,

            "items": item_rows,
            "returns": return_rows,
            "top_items": top_items,

            "salesmen": salesman_rows,
            "salesman_totals": salesman_total_rows,
            "salesman_trends": salesman_trends,

            "delivery_men": delivery_rows,

            "customers": customer_rows,
            "top_customers": top_customers,

            "branches": branch_rows,
            "branch_trends": branch_trends,

            "daily_trends": daily_rows,

            "hourly": hourly_rows,
            "hourly_channels": hourly_channel_rows,

            "money_format": currency_symbol,

            "diagnostics": {
                "orders_count": transactions,
                "domain": domain,
                "has_data": bool(orders),
            },
        }

        return result

    # =========================================================
    # PDF EXPORT
    # =========================================================

    @api.model
    def action_export_pdf(self, filters=None):
        report_data = self.get_dashboard_data(filters)

        report = self.env.ref(
            "modern_pos_reports.action_report_pos_sales_performance"
        )

        return report.report_action(
            self,
            data={
                "report_data": report_data,
            },
        )

    # =========================================================
    # EXCEL EXPORT
    # =========================================================

    @api.model
    def action_export_xlsx(self, filters=None):
        data = self.get_dashboard_data(filters)

        output = io.BytesIO()

        workbook = xlsxwriter.Workbook(
            output,
            {"in_memory": True},
        )

        title_fmt = workbook.add_format({
            "bold": True,
            "font_size": 16,
            "font_color": "#17243A",
        })

        head_fmt = workbook.add_format({
            "bold": True,
            "bg_color": "#24364B",
            "font_color": "#FFFFFF",
            "border": 0,
        })

        money_fmt = workbook.add_format({
            "num_format": "#,##0.00",
        })

        sections = [
            (
                "Sales Summary",
                ["Metric", "Value"],
                [
                    ["Total Sales", data["summary"]["total_sales"]],
                    ["Transactions", data["summary"]["transactions"]],
                    ["Unique Customers", data["summary"]["customers"]],
                    ["Average Sale", data["summary"]["avg_sale"]],
                    ["Items Qty", data["summary"]["items_qty"]],
                    ["Complimentary Qty", data["summary"]["complimentary_qty"]],
                    ["Returns Total", data["summary"]["returns_total"]],
                    ["Best Salesman", data["summary"]["best_salesman"]],
                    [
                        "Best Salesman Sales",
                        data["summary"]["best_salesman_sales"],
                    ],
                ],
            ),
            (
                "Payments",
                ["Method", "Payments", "Amount"],
                [
                    [row["method"], row["qty"], row["amount"]]
                    for row in data["payments"]
                ],
            ),
            (
                "Credit Accounts",
                ["Account", "Payments", "Amount"],
                [
                    [row["account"], row["qty"], row["amount"]]
                    for row in data["credit_accounts"]
                ],
            ),
            (
                "Items",
                ["Code", "Item", "Qty Sold", "Revenue", "Average Price"],
                [
                    [
                        row["code"],
                        row["name"],
                        row["qty"],
                        row["amount"],
                        row["avg_price"],
                    ]
                    for row in data["items"]
                ],
            ),
            (
                "Returns",
                ["Code", "Item", "Qty Returned", "Refund"],
                [
                    [
                        row["code"],
                        row["name"],
                        row["qty"],
                        row["amount"],
                    ]
                    for row in data["returns"]
                ],
            ),
            (
                "Salesman Performance",
                [
                    "Code",
                    "Salesman",
                    "Branches",
                    "Transactions",
                    "Total Sales",
                    "Average Sale",
                    "Last Sale",
                ],
                [
                    [
                        row["user_id"],
                        row["name"],
                        row["branches"],
                        row["transactions"],
                        row["sales"],
                        row["avg_sale"],
                        row["last_sale"],
                    ]
                    for row in data["salesman_totals"]
                ],
            ),
            (
                "Salesman By Branch",
                [
                    "Code",
                    "Store Name",
                    "Salesman",
                    "Transactions",
                    "Total Sales",
                    "Average Sale",
                    "Last Sale",
                ],
                [
                    [
                        row["user_id"],
                        row["config_name"],
                        row["name"],
                        row["transactions"],
                        row["sales"],
                        row["avg_sale"],
                        row["last_sale"],
                    ]
                    for row in data["salesmen"]
                ],
            ),
            (
                "Customers",
                [
                    "Customer",
                    "Orders",
                    "Total Sales",
                    "Average Order",
                    "Last Order",
                ],
                [
                    [
                        row["name"],
                        row["orders"],
                        row["sales"],
                        row["avg_order"],
                        row["last_order"],
                    ]
                    for row in data["customers"]
                ],
            ),
            (
                "Branches",
                [
                    "Branch",
                    "Transactions",
                    "Total Sales",
                    "Quantity",
                ],
                [
                    [
                        row["name"],
                        row["transactions"],
                        row["sales"],
                        row["qty"],
                    ]
                    for row in data["branches"]
                ],
            ),
            (
                "Daily Trends",
                [
                    "Date",
                    "Transactions",
                    "Quantity",
                    "Total Sales",
                ],
                [
                    [
                        row["date"],
                        row["transactions"],
                        row["qty"],
                        row["sales"],
                    ]
                    for row in data["daily_trends"]
                ],
            ),
            (
                "Delivery Performance",
                ["Delivery Man", "Deliveries", "Sales"],
                [
                    [
                        row["name"],
                        row["deliveries"],
                        row["sales"],
                    ]
                    for row in data["delivery_men"]
                ],
            ),
            (
                "Hourly Performance",
                ["Hour", "Transactions", "Qty", "Sales"],
                [
                    [
                        row["hour"],
                        row["transactions"],
                        row["qty"],
                        row["sales"],
                    ]
                    for row in data["hourly"]
                ],
            ),
            (
                "Top Items",
                ["Code", "Item", "Qty Sold", "Revenue"],
                [
                    [
                        row["code"],
                        row["name"],
                        row["qty"],
                        row["amount"],
                    ]
                    for row in data["top_items"]
                ],
            ),
        ]

        for sheet_name, headers, rows_data in sections:
            sheet = workbook.add_worksheet(sheet_name[:31])

            sheet.freeze_panes(2, 0)

            sheet.write(
                0,
                0,
                (
                    f"Q9SPORT | {sheet_name} | "
                    f"{data['filters']['date_from']} - "
                    f"{data['filters']['date_to']}"
                ),
                title_fmt,
            )

            for col, header in enumerate(headers):
                sheet.write(1, col, header, head_fmt)

            for row_index, row in enumerate(rows_data, 2):
                for col, value in enumerate(row):
                    header_name = headers[col].lower()

                    is_money = any(
                        word in header_name
                        for word in (
                            "amount",
                            "revenue",
                            "sales",
                            "price",
                            "refund",
                        )
                    )

                    if (
                        is_money
                        and isinstance(value, (int, float))
                        and not isinstance(value, bool)
                    ):
                        sheet.write_number(
                            row_index,
                            col,
                            value,
                            money_fmt,
                        )
                    elif isinstance(value, (int, float)) and not isinstance(
                        value,
                        bool,
                    ):
                        sheet.write_number(
                            row_index,
                            col,
                            value,
                        )
                    else:
                        sheet.write(
                            row_index,
                            col,
                            value if value is not None else "",
                        )

            sheet.set_column(
                0,
                max(0, len(headers) - 1),
                20,
            )

            if len(headers) > 1:
                sheet.set_column(1, 1, 38)

        workbook.close()

        xlsx_content = output.getvalue()
        output.close()

        if not xlsx_content:
            raise UserError(
                _("The Excel report could not be generated.")
            )

        attachment = self.env["ir.attachment"].sudo().create({
            "name": (
                f"Q9_POS_Sales_Performance_"
                f"{data['filters']['date_from']}_"
                f"{data['filters']['date_to']}.xlsx"
            ),
            "type": "binary",
            "raw": xlsx_content,
            "mimetype": (
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
        })

        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }


# =============================================================
# PDF REPORT MODEL
# =============================================================

class ReportPosSalesPerformanceDocument(models.AbstractModel):
    _name = "report.modern_pos_reports.report_pos_sales_performance_document"
    _description = "Q9SPORT POS Sales Performance PDF Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        report_data = (data or {}).get("report_data")

        if not isinstance(report_data, dict) or not report_data:
            raise UserError(_(
                "The PDF report data was not received. "
                "Please return to the POS Sales Performance dashboard "
                "and generate the report again."
            ))

        report_model = self.env["pos.sales.performance.report"]

        return {
            "doc_ids": docids,
            "doc_model": "pos.sales.performance.report",
            "docs": report_model.browse(docids),
            "report_data": report_data,
        }
