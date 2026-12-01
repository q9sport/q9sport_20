# -*- coding: utf-8 -*-

import logging
import re
from urllib.parse import quote

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.image import image_data_uri
from odoo.tools.misc import format_datetime

_logger = logging.getLogger(__name__)

# keys of the design dict shared by the POS (JS), the preview and the tests
DESIGN_FIELDS = {
    'layout': 'receipt_design_layout',
    'show_logo': 'receipt_design_show_logo',
    'logo_size': 'receipt_design_logo_size',
    'font_size': 'receipt_design_font_size',
    'product_code': 'receipt_design_product_code',
    'show_discount': 'receipt_design_show_discount',
    'show_customer': 'receipt_design_show_customer',
    'show_cashier': 'receipt_design_show_cashier',
    'qr_mode': 'receipt_design_qr_mode',
    'qr_url': 'receipt_design_qr_url',
    'qr_caption': 'receipt_design_qr_caption',
}


class PosConfig(models.Model):
    _inherit = 'pos.config'

    receipt_design_layout = fields.Selection(
        [('standard', 'Standard'), ('compact', 'Compact'), ('boxed', 'Boxed')],
        string='Receipt Layout', default='standard', required=True,
        help="Standard: the receipt of Odoo, unchanged; the options below are not used.\n"
             "Compact: smaller type and tight spacing, for short paper rolls.\n"
             "Boxed: framed sections (items, totals, payment) with headings.")
    receipt_design_show_logo = fields.Boolean(string='Print Logo', default=True)
    receipt_design_logo_size = fields.Selection(
        [('small', 'Small'), ('medium', 'Medium'), ('large', 'Large')],
        string='Logo Size', default='medium', required=True)
    receipt_design_font_size = fields.Selection(
        [('small', 'Small'), ('normal', 'Normal'), ('large', 'Large')],
        string='Font Size', default='normal', required=True)
    receipt_design_product_code = fields.Boolean(
        string='Print Product Codes',
        help="Print the internal reference of the product under each line.")
    receipt_design_show_discount = fields.Boolean(
        string='Print Discounts', default=True,
        help="Print the discount of each line and the total discount.")
    receipt_design_show_customer = fields.Boolean(
        string='Print Customer Details', default=True,
        help="Print the name, address and tax ID of the customer of the order.")
    receipt_design_show_cashier = fields.Boolean(string='Print Cashier', default=True)
    receipt_design_qr_mode = fields.Selection(
        [('none', 'No QR Code'), ('order', 'Order Reference'), ('url', 'Custom URL')],
        string='QR Code', default='none', required=True,
        help="Print a QR code at the bottom of the receipt.\n"
             "Order Reference: the QR code holds the order reference, e.g. to scan it back at the counter.\n"
             "Custom URL: the QR code holds your URL; {order} is replaced by the order reference.")
    receipt_design_qr_url = fields.Char(
        string='QR Code URL',
        help="For example https://shop.example.com/review?ref={order}")
    receipt_design_qr_caption = fields.Char(
        string='QR Code Caption', translate=True,
        help="A short line printed next to the QR code, e.g. 'Scan to rate your visit'.")

    @api.constrains('receipt_design_qr_mode', 'receipt_design_qr_url')
    def _check_receipt_design_qr_url(self):
        for config in self:
            if config.receipt_design_qr_mode == 'url' and not (config.receipt_design_qr_url or '').strip():
                raise ValidationError(_("Point of sale %s prints a QR code with a custom URL: set the URL.", config.name))

    def _receipt_design_values(self):
        """Design settings of this point of sale, with the keys the POS and the preview use."""
        self.ensure_one()
        return {key: self[field] for key, field in DESIGN_FIELDS.items()}

    @api.model
    def _receipt_design_classes(self, design):
        """CSS classes added to the receipt root; empty for the Standard layout (core receipt untouched).
        Mirrors receiptDesignClasses() in static/src/app/receipt_design.js."""
        if not design or design.get('layout', 'standard') == 'standard':
            return ''
        classes = [
            'prd-receipt',
            'prd-layout-%s' % design['layout'],
            'prd-font-%s' % (design.get('font_size') or 'normal'),
            'prd-logo-%s' % (design.get('logo_size') or 'medium'),
        ]
        for key, css in (('show_logo', 'prd-hide-logo'), ('show_discount', 'prd-hide-discount'),
                         ('show_customer', 'prd-hide-customer'), ('show_cashier', 'prd-hide-cashier')):
            if not design.get(key):
                classes.append(css)
        return ' '.join(classes)

    @api.model
    def _receipt_design_qr_value(self, design, reference):
        """Text encoded in the receipt QR code, or False. Mirrors receiptDesignQrValue() in JS."""
        if not design or design.get('layout', 'standard') == 'standard' or not reference:
            return False
        mode = design.get('qr_mode')
        if mode == 'order':
            return reference
        if mode == 'url' and (design.get('qr_url') or '').strip():
            return design['qr_url'].strip().replace('{order}', quote(reference, safe="!~*'()"))
        return False

    @api.model
    def _receipt_design_extra_data(self, design, reference):
        """`extra_data['receipt_design']` of the receipt templates: False for the Standard layout.
        Mirrors the patch of GeneratePrinterData.generateReceiptData() in JS."""
        classes = self._receipt_design_classes(design)
        if not classes:
            return False
        qr_value = self._receipt_design_qr_value(design, reference)
        return {
            **design,
            'classes': classes,
            'qr_src': qr_value and self.env['pos.order']._order_receipt_generate_qr_code(qr_value),
        }

    def _receipt_design_preview_data(self, design, header=False, footer=False):
        """Data of a sample paid order, in the format of pos.order.order_receipt_generate_data()."""
        self.ensure_one()
        company = self.company_id or self.env.company
        currency = self.currency_id or company.currency_id

        def fmt(amount):
            return currency.format(amount).replace('\xa0', ' ')

        reference = 'Order 00042-001-0007'
        sample = [
            # name, code, qty, unit price, discount %
            ('Desk Organizer', 'FURN_0001', 2, 5.10, 0),
            ('Office Chair', 'FURN_7777', 1, 120.00, 10),
            ('Whiteboard Pen', 'CONS_0001', 3, 1.20, 0),
        ]
        lines = []
        total = discount = 0.0
        for name, code, qty, unit, disc in sample:
            price = qty * unit * (1 - disc / 100.0)
            total += price
            discount += qty * unit - price
            lines.append({
                'qty': qty,
                'product_data': {'display_name': name, 'default_code': code},
                'product_uom_name': 'Units',
                'unit_price': fmt(unit * (1 - disc / 100.0)),
                'price_subtotal_incl': fmt(price),
                'no_discount_price': fmt(unit),
                'discount': disc,
                'combo_parent_id': False,
                'combo_line_ids': [],
                'is_service_fee_line': False,
                'customer_note': False,
            })
        tax = currency.round(total * 0.15 / 1.15)
        paid = 130.0
        config_data = self.read(['name', 'receipt_address', 'phone', 'email', 'website'])[0]
        config_data.update({'receipt_header': header or False, 'receipt_footer': footer or False})
        return {
            'order': {
                'pos_reference': reference, 'state': 'paid', 'general_customer_note': False,
                'tracking_number': False, 'floating_order_name': False, 'mobile': False,
                'amount_return': currency.round(paid - total), 'amount_return_currency': 0, 'ticket_code': 'x7k2p',
            },
            'config': config_data,
            'company': company.read(['name', 'vat'])[0],
            'partner': {'name': 'Sample Customer', 'vat': False, 'street': '12 Market Street',
                        'city': 'Brussels', 'zip': '1000', 'phone': False},
            'preset': False,
            'lines': lines,
            'payments': [{'payment_method_data': {'name': 'Cash'}, 'amount': fmt(paid)}],
            'image': {'logo': self.logo and image_data_uri(self.logo), 'invoice_qr_code': False},
            'conditions': {
                'basic_receipt': False, 'simplified_receipt': False, 'display_vat': False,
                'display_qr_code': False, 'display_url': False, 'use_self_invoicing': False,
                'module_pos_restaurant': False,
            },
            'extra_data': {
                'vat_label': company.country_id.vat_label or _("Tax ID"),
                'partner_vat_label': _("Tax ID"),
                'preset_datetime': False,
                'self_invoicing_url': False,
                'cashier_name': self.env.user.name.split(' ')[0],
                'formated_date_order': format_datetime(self.env, fields.Datetime.now()),
                'company_state_name': False,
                'company_country_name': False,
                'tips_configuration': False,
                'service_fee': False,
                'total_item_count': sum(line[2] for line in sample),
                'prices': {
                    'same_tax_base': True,
                    'discount_amount': fmt(-discount),
                    'rounding_amount': False,
                    'tax_amount': fmt(tax),
                    'total_amount': fmt(total),
                    'subtotal_amount': fmt(total - tax),
                    'taxes': [{'name': '15%', 'amount': fmt(tax), 'amount_base': fmt(total - tax)}],
                },
                'receipt_design': self._receipt_design_extra_data(design, reference),
            },
        }

    def _receipt_design_preview_html(self, design, header=False, footer=False):
        """Render the receipt of Odoo (with the templates of this module) for a sample order.
        The <html id="pos-receipt"> root becomes a <div> so the scoped receipt styles stay inside."""
        self.ensure_one()
        try:
            html = self.env['ir.qweb']._render(
                'point_of_sale.pos_order_receipt', self._receipt_design_preview_data(design, header, footer))
        except Exception as error:  # an add-on template may expect data the sample does not have
            _logger.warning("Receipt preview of %s could not be rendered: %s", self.display_name, error)
            return Markup('<div class="prd-preview text-muted">%s</div>') % _("The preview is not available.")
        html = re.sub(r'</?head>|<meta[^>]*>', '', str(html))
        html = html.replace('<html id="pos-receipt">', '<div id="pos-receipt">', 1).replace('</html>', '</div>')
        note = ''
        if not self._receipt_design_classes(design):
            note = Markup('<div class="prd-preview-note">%s</div>') % _(
                "Standard layout: this is the receipt of Odoo, printed as is. "
                "Choose Compact or Boxed to use the options.")
        return Markup('<div class="prd-preview">%s<div class="prd-paper">%s</div></div>') % (note, Markup(html))
