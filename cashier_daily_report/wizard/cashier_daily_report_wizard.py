from odoo import api, fields, models
from odoo.exceptions import UserError
from datetime import datetime, time
import io
import pytz


class CashierDailyReportWizard(models.TransientModel):
    _name = 'cashier.daily.report.wizard'
    _description = 'Cashier Daily Report Wizard'

    cashier_id = fields.Many2one(
        'res.users',
        string='Cashier',
        required=True,
    )

    pos_config_id = fields.Many2one(
        'pos.config',
        string='Point of Sale',
        help='Optional POS filter. Leave empty for all POS branches.',
    )

    payment_method_id = fields.Many2one(
        'pos.payment.method',
        string='Payment Method',
        help='Leave empty to include all payment methods.',
    )

    invoice_status = fields.Selection(
        [
            ('all', 'All Invoices'),
            ('paid', 'INVOICE-PAID'),
            ('not_paid', 'INVOICE-NOT PAID'),
        ],
        string='Invoice Status',
        default='all',
        required=True,
    )

    date_from = fields.Date(
        string='From Date',
        required=True,
        default=fields.Date.context_today,
    )

    date_to = fields.Date(
        string='To Date',
        required=True,
        default=fields.Date.context_today,
    )

    from_time = fields.Float(
        string='From Time',
        required=True,
        default=0.0,
        help='24-hour format. Example: 8.5 means 08:30.',
    )

    to_time = fields.Float(
        string='To Time',
        required=True,
        default=23.99,
        help='24-hour format. Example: 18.5 means 18:30.',
    )

    def _get_range(self):
        self.ensure_one()

        if self.date_to < self.date_from:
            raise UserError('To Date must be on or after From Date.')

        def to_clock(value):
            total_minutes = int(round((value or 0.0) * 60))
            total_minutes = max(0, min(total_minutes, 1439))
            return time(
                total_minutes // 60,
                total_minutes % 60,
            )

        start_time = to_clock(self.from_time)
        end_time = to_clock(self.to_time)

        if (
            self.date_from == self.date_to
            and end_time <= start_time
        ):
            raise UserError(
                'End time must be later than start time for a single day.'
            )

        start_local = datetime.combine(self.date_from, start_time)
        end_local = datetime.combine(self.date_to, end_time)

        tz_name = (
            self.env.context.get('tz')
            or self.env.user.tz
            or 'UTC'
        )

        try:
            tz = pytz.timezone(tz_name)
        except Exception:
            tz = pytz.UTC

        try:
            start = (
                tz.localize(start_local)
                .astimezone(pytz.UTC)
                .replace(tzinfo=None)
            )
            end = (
                tz.localize(end_local)
                .astimezone(pytz.UTC)
                .replace(tzinfo=None)
            )
        except Exception:
            raise UserError(
                'Unable to convert the selected date and time to UTC.'
            )

        if end <= start:
            raise UserError('The report end must be later than the start.')

        return start, end

    def _get_orders(self):
        self.ensure_one()

        start, end = self._get_range()

        domain = [
            ('user_id', '=', self.cashier_id.id),
            ('date_order', '>=', fields.Datetime.to_string(start)),
            ('date_order', '<=', fields.Datetime.to_string(end)),
            ('state', 'in', ['paid', 'done', 'invoiced']),
        ]

        if self.pos_config_id:
            domain.append(('config_id', '=', self.pos_config_id.id))

        orders = self.env['pos.order'].search(
            domain,
            order='date_order asc',
        )

        # Keep orders containing the selected payment method.
        if self.payment_method_id:
            orders = orders.filtered(
                lambda order: any(
                    payment.payment_method_id.id == self.payment_method_id.id
                    for payment in order.payment_ids
                )
            )

        # Filter according to the related invoice payment state.
        if self.invoice_status == 'paid':
            orders = orders.filtered(
                lambda order: (
                    bool(order.account_move)
                    and order.account_move.payment_state == 'paid'
                )
            )

        elif self.invoice_status == 'not_paid':
            orders = orders.filtered(
                lambda order: (
                    not order.account_move
                    or order.account_move.payment_state != 'paid'
                )
            )

        return orders

    def _get_report_data(self):
        self.ensure_one()

        orders = self._get_orders()

        if not orders:
            raise UserError(
                'No POS orders were found for this cashier and '
                'date/time range. Check the cashier, POS, payment '
                'method, invoice status, and selected time range.'
            )

        currency = (
            orders[:1].currency_id
            or self.env.company.currency_id
        )

        payment_totals = {}
        payment_qty = {}
        credit_totals = {}
        credit_qty = {}
        product_map = {}

        hourly = {
            hour: {
                'orders': set(),
                'qty': 0.0,
                'amount': 0.0,
            }
            for hour in range(24)
        }

        return_lines = []

        total_qty = 0.0
        total_sales = 0.0
        refund_total = 0.0
        refund_qty = 0.0

        for order in orders:
            total_sales += order.amount_total

            # Convert the order time to the user's timezone for hourly report.
            order_hour = 0
            if order.date_order:
                order_datetime = fields.Datetime.context_timestamp(
                    self,
                    order.date_order,
                )
                order_hour = order_datetime.hour

            hourly[order_hour]['orders'].add(order.id)

            for line in order.lines:
                qty = line.qty
                total_qty += qty

                hourly[order_hour]['qty'] += qty
                hourly[order_hour]['amount'] += line.price_subtotal_incl

                product = line.product_id
                product_key = product.id

                if product_key not in product_map:
                    product_map[product_key] = {
                        'code': product.default_code or '',
                        'name': product.display_name,
                        'qty': 0.0,
                        'amount': 0.0,
                    }

                product_map[product_key]['qty'] += qty
                product_map[product_key]['amount'] += line.price_subtotal_incl

                if qty < 0:
                    refund_qty += abs(qty)
                    refund_total += abs(line.price_subtotal_incl)

                    return_lines.append({
                        'code': product.default_code or '',
                        'name': product.display_name,
                        'qty': abs(qty),
                        'amount': abs(line.price_subtotal_incl),
                    })

            # Payment method totals.
            for payment in order.payment_ids:
                if (
                    self.payment_method_id
                    and payment.payment_method_id.id != self.payment_method_id.id
                ):
                    continue

                method_name = (
                    payment.payment_method_id.display_name
                    or 'Payment'
                )

                payment_totals[method_name] = (
                    payment_totals.get(method_name, 0.0)
                    + payment.amount
                )

                payment_qty[method_name] = (
                    payment_qty.get(method_name, 0) + 1
                )

                credit_totals[method_name] = (
                    credit_totals.get(method_name, 0.0)
                    + payment.amount
                )

                credit_qty[method_name] = (
                    credit_qty.get(method_name, 0) + 1
                )

        payment_rows = [
            {
                'name': name,
                'count': payment_qty[name],
                'amount': amount,
            }
            for name, amount in sorted(payment_totals.items())
        ]

        credit_rows = [
            {
                'name': name,
                'count': credit_qty[name],
                'amount': amount,
            }
            for name, amount in sorted(credit_totals.items())
        ]

        invoice_status_label = dict(
            self._fields['invoice_status'].selection
        ).get(self.invoice_status, 'All Invoices')

        return {
            'orders': orders,
            'order_count': len(orders),
            'total_qty': total_qty,
            'total_sales': total_sales,

            'payments': payment_rows,
            'credit_accounts': credit_rows,

            'items': sorted(
                product_map.values(),
                key=lambda item: -item['amount'],
            ),

            'returns': return_lines,
            'refund_qty': refund_qty,
            'refund_total': refund_total,

            'hourly': [
                {
                    'hour': hour,
                    'transactions': len(hourly[hour]['orders']),
                    'qty': hourly[hour]['qty'],
                    'amount': hourly[hour]['amount'],
                }
                for hour in range(24)
            ],

            'cashier': self.cashier_id.name,

            'pos': (
                self.pos_config_id.display_name
                if self.pos_config_id
                else 'All POS'
            ),

            'payment_method': (
                self.payment_method_id.display_name
                if self.payment_method_id
                else 'All Payment Methods'
            ),

            'invoice_status': invoice_status_label,

            'date_from': self.date_from,
            'date_to': self.date_to,

            'time_from': '%02d:%02d' % (
                int(self.from_time),
                int(round((self.from_time % 1) * 60)),
            ),

            'time_to': '%02d:%02d' % (
                int(self.to_time),
                int(round((self.to_time % 1) * 60)),
            ),

            'currency': currency,
        }

    def action_print_pdf(self):
        self.ensure_one()

        # IMPORTANT:
        # Build the same report data used by Excel, then pass it
        # explicitly to the QWeb PDF report.
        report_data = self._get_report_data()

        report = self.env.ref(
            'cashier_daily_report.action_report_cashier_daily'
        )

        return report.report_action(
            self,
            data=report_data,
        )

    def action_export_excel(self):
        self.ensure_one()

        data = self._get_report_data()

        try:
            import xlsxwriter
        except ImportError:
            raise UserError(
                'Excel export requires the Python package '
                'xlsxwriter to be available on the Odoo server.'
            )

        output = io.BytesIO()

        workbook = xlsxwriter.Workbook(
            output,
            {'in_memory': True},
        )

        sheet = workbook.add_worksheet('Cashier Report')

        title = workbook.add_format({
            'bold': True,
            'font_size': 16,
            'font_color': '#FFFFFF',
            'bg_color': '#344F70',
            'align': 'center',
            'valign': 'vcenter',
        })

        header = workbook.add_format({
            'bold': True,
            'font_color': '#FFFFFF',
            'bg_color': '#526F91',
            'border': 1,
        })

        money = workbook.add_format({
            'num_format': '#,##0.00',
        })

        label = workbook.add_format({
            'bold': True,
            'font_color': '#344F70',
        })

        sheet.merge_range('A1:D1', 'CASHIER DAILY REPORT', title)
        sheet.set_row(0, 30)

        sheet.write('A2', 'Cashier', label)
        sheet.write('B2', data['cashier'])

        sheet.write('A3', 'POS', label)
        sheet.write('B3', data['pos'])

        sheet.write('A4', 'Payment Method', label)
        sheet.write('B4', data['payment_method'])

        sheet.write('A5', 'Invoice Status', label)
        sheet.write('B5', data['invoice_status'] or '')

        sheet.write('A6', 'From', label)
        sheet.write(
            'B6',
            '%s %s' % (data['date_from'], data['time_from']),
        )

        sheet.write('C6', 'To', label)
        sheet.write(
            'D6',
            '%s %s' % (data['date_to'], data['time_to']),
        )

        row = 8

        sheet.write_row(
            row,
            0,
            ['Daily Sales / Payment Methods', 'Transactions', 'Total'],
            header,
        )
        row += 1

        for payment in data['payments']:
            sheet.write(row, 0, payment['name'])
            sheet.write(row, 1, payment['count'])
            sheet.write(row, 2, payment['amount'], money)
            row += 1

        sheet.write(row, 0, 'Total Sales', label)
        sheet.write(row, 1, data['order_count'])
        sheet.write(row, 2, data['total_sales'], money)
        row += 2

        sheet.write_row(
            row,
            0,
            ['Credit / Payment Accounts', 'Count', 'Total'],
            header,
        )
        row += 1

        for payment in data['credit_accounts']:
            sheet.write(row, 0, payment['name'])
            sheet.write(row, 1, payment['count'])
            sheet.write(row, 2, payment['amount'], money)
            row += 1

        row += 1

        sheet.write_row(
            row,
            0,
            ['Items', 'Item Code', 'Qty', 'Total'],
            header,
        )
        row += 1

        for item in data['items']:
            sheet.write(row, 0, item['name'])
            sheet.write(row, 1, item['code'])
            sheet.write(row, 2, item['qty'])
            sheet.write(row, 3, item['amount'], money)
            row += 1

        row += 1

        sheet.write_row(
            row,
            0,
            ['Returns', 'Item Code', 'Qty', 'Refund'],
            header,
        )
        row += 1

        for item in data['returns']:
            sheet.write(row, 0, item['name'])
            sheet.write(row, 1, item['code'])
            sheet.write(row, 2, item['qty'])
            sheet.write(row, 3, item['amount'], money)
            row += 1

        row += 1

        sheet.write_row(
            row,
            0,
            ['Hourly Performance', 'Transactions', 'Qty', 'Sales'],
            header,
        )
        row += 1

        for hour_data in data['hourly']:
            sheet.write(
                row,
                0,
                '%02d:00' % hour_data['hour'],
            )
            sheet.write(row, 1, hour_data['transactions'])
            sheet.write(row, 2, hour_data['qty'])
            sheet.write(row, 3, hour_data['amount'], money)
            row += 1

        sheet.set_column('A:A', 42)
        sheet.set_column('B:B', 24)
        sheet.set_column('C:D', 18)

        workbook.close()
        output.seek(0)

        filename = 'Cashier_Report_%s.xlsx' % (
            self.cashier_id.name.replace(' ', '_')
        )

        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'raw': output.getvalue(),
            'mimetype': (
                'application/vnd.openxmlformats-officedocument.'
                'spreadsheetml.sheet'
            ),
        })

        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }
