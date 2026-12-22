# -*- coding: utf-8 -*-
from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import UserError


# =========================================================
# PRODUCT DATA HELPERS
# =========================================================

def _get_product_field_val(product, fname, env, purchase_line=None):
    """
    Retrieve formatted product value.
    Supports Arabic name, barcode, QR, currency, category,
    sales price and normal product fields.
    """

    if not product:
        return ''

    # Arabic Product Name
    if fname == 'arabic_name':
        if 'arabic_name' in product._fields:
            return product.arabic_name or ''

        return (
            product.with_context(lang='ar_001').name
            or product.with_context(lang='ar').name
            or ''
        )

    # QR Code
    elif fname == 'qr_code':
        return (
            product.barcode
            or product.default_code
            or str(product.id)
        )

    # Barcode
    elif fname == 'barcode':
        return (
            product.barcode
            or product.default_code
            or str(product.id)
        )

    # Currency: Sales Price is stored/displayed in the company's currency.
    elif fname == 'currency_id':
        return env.company.currency_id.name or ''

    elif fname == 'currency_symbol':
        return env.company.currency_id.symbol or ''

    # Sales Price (never use the Purchase Order unit price).
    elif fname == 'price_unit':
        return str(product.list_price or 0.0)

    # Product Category
    elif fname == 'categ_id':
        return product.categ_id.display_name or ''

    # Sales Price
    elif fname == 'list_price':
        return str(product.list_price or 0.0)

    # Product Name
    elif fname == 'name':
        return product.name or ''

    # Product Type
    elif fname == 'type':
        if 'type' in product._fields:
            selection_dict = dict(
                product._fields['type']._description_selection(env)
            )
            return (
                selection_dict.get(product.type)
                or str(product.type or '')
            )

        return ''

    # Any other product field
    elif fname in product._fields:
        value = product[fname]

        if not value:
            return ''

        if hasattr(value, 'display_name'):
            return value.display_name or ''

        if hasattr(value, 'name'):
            return value.name or ''

        return str(value)

    return ''


# =========================================================
# PREPARE PURCHASE ORDER BARCODE DATA
# =========================================================

def _prepare_purchase_barcode_data(env, wizard):
    """
    Prepare barcode report data using purchase order lines.

    Each product is converted into report data containing:
    Arabic name, English name, barcode, QR, sales price,
    currency, quantity and dynamic field values.
    """

    quantity_by_product = defaultdict(list)

    for wizard_line in wizard.line_ids.filtered(
        lambda line: line.selected
    ):

        product = wizard_line.product_id
        purchase_line = wizard_line.purchase_line_id

        if not product:
            continue

        # Barcode
        barcode_value = (
            wizard_line.barcode
            or product.barcode
            or product.default_code
            or str(product.id)
        )

        # Arabic Name
        if 'arabic_name' in product._fields:
            arabic_name = product.arabic_name or ''
        else:
            arabic_name = (
                product.with_context(lang='ar_001').name
                or product.with_context(lang='ar').name
                or ''
            )

        # English Name
        english_name = (
            product.with_context(lang='en_US').name
            or product.name
            or ''
        )

        # Sales Price
        # Always use the product's configured Sales Price (list_price),
        # including when the wizard was opened from a Purchase Order.
        # Sales Price uses the company's currency, not the PO currency.
        sales_price = product.list_price or 0.0
        currency = env.company.currency_id

        # Quantity
        quantity = max(
            1,
            int(wizard_line.quantity or 1)
        )

        # Product Category
        category_name = (
            product.categ_id.display_name
            if product.categ_id
            else ''
        )

        # QR Code
        qr_value = (
            product.barcode
            or product.default_code
            or str(product.id)
        )

        # Dynamic Fields
        dynamic_fields = []

        dynamic_field_names = [
            'arabic_name',
            'name',
            'barcode',
            'qr_code',
            'categ_id',
            'price_unit',
            'currency_id',
            'currency_symbol',
        ]

        for field_name in dynamic_field_names:
            dynamic_fields.append({
                'fname': field_name,
                'val': _get_product_field_val(
                    product,
                    field_name,
                    env,
                    purchase_line=purchase_line,
                ),
            })

        # Report Data
        item_data = {
            'product_id': product.id,

            'barcode': barcode_value,
            'qr_code': qr_value,

            'arabic_name': arabic_name,
            'product_name': english_name,

            'categ_name': category_name,

            'price': str(currency.round(sales_price)),

            'currency_id': currency.name or '',
            'currency_symbol': currency.symbol or '',

            'qty': quantity,

            'field_lines': dynamic_fields,

            'purchase_line_id': purchase_line.id
            if purchase_line else False,
        }

        quantity_by_product[product].append(item_data)

    return quantity_by_product


# =========================================================
# PRODUCT TEMPLATE LIST ACTION
# =========================================================

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def action_open_product_barcode_wizard(self):
        """Open a pre-filled barcode wizard for selected product templates.

        This action is separate from the Purchase Order flow. Each line is
        created with product_id explicitly supplied, avoiding empty required
        product lines in the transient One2many.
        """
        templates = self.exists()
        if not templates:
            raise UserError(_('Please select at least one product.'))

        products = templates.mapped('product_variant_ids').exists()
        if not products:
            raise UserError(_(
                'No product variants were found for the selected products.'
            ))

        line_commands = []
        seen_product_ids = set()
        for product in products:
            if not product or not product.id or product.id in seen_product_ids:
                continue
            seen_product_ids.add(product.id)
            line_commands.append((0, 0, {
                'selected': True,
                'product_id': product.id,
                'barcode': (
                    product.barcode
                    or product.default_code
                    or str(product.id)
                ),
                'quantity': 1,
            }))

        if not line_commands:
            raise UserError(_('No valid products were selected.'))

        wizard = self.env['purchase.order.barcode.wizard'].create({
            'purchase_order_id': False,
            'line_ids': line_commands,
        })

        view = self.env.ref(
            'odoo_dynamic_dashboard.view_product_barcode_wizard_form'
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Print Product Barcodes'),
            'res_model': 'purchase.order.barcode.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'target': 'new',
        }


# =========================================================
# STOCK LOCATION LIST ACTION
# =========================================================

class StockLocation(models.Model):
    _inherit = 'stock.location'

    def action_open_barcode_wizard(self):
        """Open the barcode wizard for all locations selected in the list."""
        locations = self.exists()
        if not locations:
            raise UserError(_('Please select at least one location.'))

        wizard = self.env['purchase.order.barcode.wizard'].create({
            'purchase_order_id': False,
            'location_ids': [(6, 0, locations.ids)],
            'location_line_ids': [
                (0, 0, {
                    'location_id': location.id,
                    'selected': True,
                    'quantity': 1,
                })
                for location in locations
            ],
        })

        view = self.env.ref(
            'odoo_dynamic_dashboard.view_location_barcode_wizard_form'
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Print Location Barcodes'),
            'res_model': 'purchase.order.barcode.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'target': 'new',
        }


# =========================================================
# PURCHASE ORDER BARCODE WIZARD
# =========================================================

class PurchaseOrderBarcodeWizard(models.TransientModel):
    _name = 'purchase.order.barcode.wizard'
    _description = 'Purchase Order Barcode Wizard'

    purchase_order_id = fields.Many2one(
        'purchase.order',
        string='Purchase Order',
        readonly=True,
    )

    location_ids = fields.Many2many(
        'stock.location',
        'purchase_order_barcode_wizard_stock_location_rel',
        'wizard_id',
        'location_id',
        string='Locations',
        readonly=True,
    )

    location_line_ids = fields.One2many(
        'purchase.order.barcode.wizard.location.line',
        'wizard_id',
        string='Location Labels',
    )

    barcode_type = fields.Selection(
        [
            ('code128', 'Code128'),
            ('qr', 'QR Code'),
        ],
        string='Barcode Type',
        default='code128',
        required=True,
    )

    label_format = fields.Selection(
        [
            ('dynamic', 'Dynamic Card 50x25mm'),
            ('dymo', 'Dymo'),
            ('2x7', '2 x 7'),
            ('4x7', '4 x 7'),
            ('4x12', '4 x 12'),
            ('zpl', 'ZPL'),
        ],
        string='Label Format',
        default='dynamic',
        required=True,
    )

    line_ids = fields.One2many(
        'purchase.order.barcode.wizard.line',
        'wizard_id',
        string='Products',
    )

    # =====================================================
    # PRINT SELECTED PRODUCTS
    # =====================================================

    def action_print_selected(self):
        return self.action_print_barcodes()

    def action_print_barcodes(self):
        self.ensure_one()

        # Locations use their own report data path, not product wizard lines.
        if self.location_ids:
            return self._action_print_location_barcodes()

        selected_lines = self.line_ids.filtered(
            lambda line: line.selected
        )

        if not selected_lines:
            raise UserError(
                _('Please select at least one product.')
            )

        for line in selected_lines:
            if not line.product_id:
                raise UserError(
                    _('A selected line has no product.')
                )

            if line.quantity <= 0:
                raise UserError(
                    _('Product quantity must be greater than zero.')
                )

            if not (
                line.barcode
                or line.product_id.barcode
                or line.product_id.default_code
            ):
                raise UserError(
                    _(
                        'Product %s has no barcode or internal reference.'
                    ) % line.product_id.display_name
                )

        return self._print_barcode_report()

    def _action_print_location_barcodes(self):
        """Validate per-location quantities, then open the existing PDF report."""
        self.ensure_one()

        selected_lines = self.location_line_ids.filtered(
            lambda line: line.selected
        )

        # Backward compatibility for any older wizard containing only location_ids.
        if not selected_lines and self.location_ids and not self.location_line_ids:
            selected_locations = self.location_ids.exists()
            if not selected_locations:
                raise UserError(_('Please select at least one location.'))
            commands = [(0, 0, {
                'location_id': location.id,
                'selected': True,
                'quantity': 1,
            }) for location in selected_locations]
            self.write({'location_line_ids': commands})
            selected_lines = self.location_line_ids.filtered(
                lambda line: line.selected
            )

        if not selected_lines:
            raise UserError(_('Please select at least one location to print.'))

        invalid_quantity_lines = selected_lines.filtered(
            lambda line: int(line.quantity or 0) <= 0
        )
        if invalid_quantity_lines:
            names = ', '.join(
                invalid_quantity_lines.mapped('location_id.display_name')
            )
            raise UserError(_(
                'The print quantity must be greater than zero for these locations:\n%s'
            ) % names)

        lines_without_barcode = selected_lines.filtered(
            lambda line: not (line.location_id.barcode or '').strip()
        )
        if lines_without_barcode:
            names = ', '.join(
                lines_without_barcode.mapped('location_id.display_name')
            )
            raise UserError(_(
                'The following locations do not have a barcode:\n%s'
            ) % names)

        return self._print_barcode_report()

    def _print_barcode_report(self):
        """Select the existing report according to the chosen label format."""
        self.ensure_one()

        if self.label_format == 'zpl':
            raise UserError(
                _('ZPL printing is not supported by this PDF report.')
            )

        report_xmlid = (
            'odoo_dynamic_dashboard.action_purchase_order_barcodes_dynamic'
            if self.label_format == 'dynamic'
            else 'odoo_dynamic_dashboard.action_purchase_order_barcodes'
        )

        report = self.env.ref(
            report_xmlid,
            raise_if_not_found=False,
        )

        if not report:
            raise UserError(
                _('Barcode report was not found.')
            )

        return report.report_action(self)



# =========================================================
# STOCK LOCATION BARCODE WIZARD LINE
# =========================================================

class PurchaseOrderBarcodeWizardLocationLine(models.TransientModel):
    _name = 'purchase.order.barcode.wizard.location.line'
    _description = 'Stock Location Barcode Wizard Line'
    _order = 'id'

    wizard_id = fields.Many2one(
        'purchase.order.barcode.wizard',
        string='Wizard',
        required=True,
        ondelete='cascade',
        index=True,
    )

    selected = fields.Boolean(
        string='Print',
        default=True,
    )

    location_id = fields.Many2one(
        'stock.location',
        string='Location',
        required=True,
        readonly=True,
        ondelete='cascade',
    )

    barcode = fields.Char(
        string='Barcode',
        related='location_id.barcode',
        readonly=True,
    )

    quantity = fields.Integer(
        string='Copies',
        default=1,
        required=True,
    )


# =========================================================
# PURCHASE ORDER BARCODE WIZARD LINE
# =========================================================

class PurchaseOrderBarcodeWizardLine(models.TransientModel):
    _name = 'purchase.order.barcode.wizard.line'
    _description = 'Purchase Order Barcode Wizard Line'

    wizard_id = fields.Many2one(
        'purchase.order.barcode.wizard',
        string='Wizard',
        required=True,
        ondelete='cascade',
    )

    selected = fields.Boolean(
        string='Select',
        default=True,
    )

    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
    )

    purchase_line_id = fields.Many2one(
        'purchase.order.line',
        string='Purchase Order Line',
    )

    price_unit = fields.Float(
        string='Sales Price',
        compute='_compute_display_price',
        readonly=True,
    )

    display_currency_id = fields.Many2one(
        'res.currency',
        string='Display Currency',
        compute='_compute_display_price',
    )

    display_price = fields.Monetary(
        string='Price',
        currency_field='display_currency_id',
        compute='_compute_display_price',
    )

    @api.depends(
        'product_id',
        'product_id.list_price',
    )
    def _compute_display_price(self):
        for line in self:
            sales_price = line.product_id.list_price if line.product_id else 0.0

            # Keep every displayed price consistent with the product Sales Price.
            line.price_unit = sales_price
            line.display_price = sales_price
            line.display_currency_id = line.env.company.currency_id

    barcode = fields.Char(
        string='Barcode',
    )

    quantity = fields.Integer(
        string='Copies',
        default=1,
    )


# =========================================================
# PURCHASE ORDER BARCODE REPORT
# =========================================================

class PurchaseOrderBarcodeReport(models.AbstractModel):
    _name = 'report.odoo_dynamic_dashboard.purchase_order_barcode_template'
    _description = 'Purchase Order Barcode Report'

    @api.model
    def _get_report_values(self, docids, data=None):

        data = data or {}

        wizards = self.env[
            'purchase.order.barcode.wizard'
        ].browse(docids).exists()

        if not wizards:
            raise UserError(
                _('No barcode wizard was found.')
            )

        wizard = wizards[0]

        # Stock-location flow: repeat each location label by its own quantity.
        if wizard.location_ids or wizard.location_line_ids:
            location_labels = []
            selected_lines = wizard.location_line_ids.filtered(
                lambda line: line.selected
            )

            # Build simple (location, quantity) pairs. The fallback keeps older
            # wizard records containing only location_ids printable once each.
            if selected_lines:
                location_entries = [
                    (line.location_id, int(line.quantity or 0))
                    for line in selected_lines
                ]
            else:
                location_entries = [
                    (location, 1)
                    for location in wizard.location_ids
                ]

            location_entries.sort(
                key=lambda entry: (
                    entry[0].complete_name or entry[0].name or ''
                ).lower()
            )

            for location, quantity in location_entries:
                if not location or quantity <= 0:
                    continue

                barcode_value = (location.barcode or '').strip()
                if not barcode_value:
                    raise UserError(_(
                        'Location %s does not have a barcode.'
                    ) % location.display_name)

                for copy_number in range(1, quantity + 1):
                    location_labels.append({
                        'location': location,
                        'name': location.display_name,
                        'location_name': location.name,
                        'complete_name': location.complete_name or location.name,
                        'barcode': barcode_value,
                        'qr_code': barcode_value,
                        'copy_number': copy_number,
                        'quantity': quantity,
                    })

            return {
                'doc_ids': wizard.ids,
                'doc_model': 'purchase.order.barcode.wizard',
                'docs': wizard,
                'wizard': wizard,
                'quantity': {},
                'labels': [],
                'location_labels': location_labels,
                'is_location_print': True,
                'label_count': len(location_labels),
                'get_product_field_val': (
                    lambda product, fname:
                    _get_product_field_val(product, fname, self.env)
                ),
            }

        # Existing product / purchase-order flow is retained unchanged.
        quantity_by_product = _prepare_purchase_barcode_data(
            self.env,
            wizard,
        )

        labels = []
        for product, item_list in quantity_by_product.items():
            for item_data in item_list:
                for copy_number in range(int(item_data.get('qty', 1))):
                    labels.append({
                        'product': product,
                        'item_data': item_data,
                        'copy_number': copy_number + 1,
                    })

        return {
            'doc_ids': wizard.ids,
            'doc_model': 'purchase.order.barcode.wizard',
            'docs': wizard,
            'wizard': wizard,
            'quantity': quantity_by_product,
            'labels': labels,
            'location_labels': [],
            'is_location_print': False,
            'label_count': len(labels),
            'get_product_field_val': (
                lambda product, fname:
                _get_product_field_val(product, fname, self.env)
            ),
        }
