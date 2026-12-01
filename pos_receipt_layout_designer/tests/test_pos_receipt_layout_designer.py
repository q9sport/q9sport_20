# -*- coding: utf-8 -*-

import re

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.addons.point_of_sale.tests.common import TestPoSCommon


def receipt_classes(html):
    """Classes of the receipt root div (the inline styles of the receipt mention every class)."""
    root = re.search(r'<div([^>]*)style="padding-left: 3px; padding-right: 3px;"([^>]*)>', str(html))
    found = root and re.search(r'class="([^"]*)"', root.group(1) + root.group(2))
    return found.group(1).split() if found else []


@tagged('post_install', '-at_install')
class TestPosReceiptLayoutDesigner(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.config = cls.env['pos.config'].create({'name': 'Design Shop'})
        cls.other_config = cls.env['pos.config'].create({'name': 'Second Shop'})
        cls.PosConfig = cls.env['pos.config']

    def _settings(self, config, **values):
        return self.env['res.config.settings'].create({'pos_config_id': config.id, **values})

    def test_defaults_keep_standard_receipt(self):
        """A new point of sale prints the Odoo receipt: no class, no QR code."""
        design = self.config._receipt_design_values()
        self.assertEqual(design['layout'], 'standard')
        self.assertTrue(design['show_logo'])
        self.assertTrue(design['show_discount'])
        self.assertTrue(design['show_customer'])
        self.assertTrue(design['show_cashier'])
        self.assertFalse(design['product_code'])
        self.assertEqual(design['qr_mode'], 'none')
        self.assertEqual(self.PosConfig._receipt_design_classes(design), '')
        self.assertFalse(self.PosConfig._receipt_design_qr_value(design, 'Order 00001-001-0001'))

    def test_standard_ignores_options(self):
        """Options set while the layout is Standard change nothing on the receipt."""
        self.config.write({
            'receipt_design_product_code': True,
            'receipt_design_show_cashier': False,
            'receipt_design_qr_mode': 'order',
        })
        design = self.config._receipt_design_values()
        self.assertEqual(self.PosConfig._receipt_design_classes(design), '')
        self.assertFalse(self.PosConfig._receipt_design_qr_value(design, 'Order 00001-001-0001'))

    def test_compact_classes(self):
        self.config.write({
            'receipt_design_layout': 'compact',
            'receipt_design_font_size': 'small',
            'receipt_design_logo_size': 'small',
            'receipt_design_show_discount': False,
            'receipt_design_show_customer': False,
        })
        classes = self.PosConfig._receipt_design_classes(self.config._receipt_design_values()).split()
        for css in ('prd-receipt', 'prd-layout-compact', 'prd-font-small', 'prd-logo-small',
                    'prd-hide-discount', 'prd-hide-customer'):
            self.assertIn(css, classes)
        self.assertNotIn('prd-hide-logo', classes)
        self.assertNotIn('prd-hide-cashier', classes)

    def test_qr_value(self):
        self.config.write({'receipt_design_layout': 'boxed', 'receipt_design_qr_mode': 'order'})
        ref = 'Order 00042-001-0007'
        self.assertEqual(self.PosConfig._receipt_design_qr_value(self.config._receipt_design_values(), ref), ref)
        self.config.write({
            'receipt_design_qr_mode': 'url',
            'receipt_design_qr_url': ' https://shop.example.com/review?ref={order}&again={order} ',
        })
        self.assertEqual(
            self.PosConfig._receipt_design_qr_value(self.config._receipt_design_values(), ref),
            'https://shop.example.com/review?ref=Order%2000042-001-0007&again=Order%2000042-001-0007')

    def test_qr_url_required(self):
        """Custom URL mode without a URL is refused."""
        with self.assertRaises(ValidationError):
            self.config.write({'receipt_design_qr_mode': 'url', 'receipt_design_qr_url': '  '})

    def test_settings_per_point_of_sale(self):
        """Saving the settings of one point of sale leaves the other one as it is."""
        settings = self._settings(
            self.config, pos_receipt_design_layout='compact', pos_receipt_design_product_code=True)
        settings.execute()
        self.assertEqual(self.config.receipt_design_layout, 'compact')
        self.assertTrue(self.config.receipt_design_product_code)
        self.assertEqual(self.other_config.receipt_design_layout, 'standard')
        self.assertFalse(self.other_config.receipt_design_product_code)

    def test_preview_boxed(self):
        """The preview renders the sample order with the chosen layout, codes and QR code."""
        settings = self._settings(
            self.config,
            pos_receipt_design_layout='boxed',
            pos_receipt_design_product_code=True,
            pos_receipt_design_show_cashier=False,
            pos_receipt_design_qr_mode='order',
            pos_receipt_design_qr_caption='Scan me',
        )
        html = str(settings.pos_receipt_design_preview)
        classes = receipt_classes(html)
        self.assertIn('prd-layout-boxed', classes)
        self.assertIn('prd-hide-cashier', classes)
        self.assertIn('[FURN_0001]', html)
        self.assertIn('class="prd-section-title"', html)
        self.assertIn('class="prd-qr-image" src="data:image/png;base64,', html)
        self.assertIn('Scan me', html)
        self.assertIn('<div id="pos-receipt">', html, "The receipt root is a div, so its styles stay scoped")
        self.assertNotIn('<html', html)
        self.assertNotIn('prd-preview-note', html)

    def test_preview_follows_changes(self):
        """The preview is recomputed when an option changes, before saving."""
        settings = self._settings(self.config, pos_receipt_design_layout='compact')
        self.assertIn('prd-layout-compact', receipt_classes(settings.pos_receipt_design_preview))
        self.assertNotIn('[FURN_0001]', str(settings.pos_receipt_design_preview))
        settings.pos_receipt_design_product_code = True
        self.assertIn('[FURN_0001]', str(settings.pos_receipt_design_preview))
        settings.pos_receipt_design_layout = 'standard'
        html = str(settings.pos_receipt_design_preview)
        self.assertIn('prd-preview-note', html)
        self.assertEqual(receipt_classes(html), [])
        self.assertNotIn('[FURN_0001]', html)
        self.assertNotIn('class="prd-', html.split('<div id="pos-receipt">')[1])

    def test_preview_header_footer(self):
        """The header and footer of Bills & Receipts appear in the preview."""
        settings = self._settings(
            self.config,
            pos_receipt_design_layout='compact',
            pos_use_header_or_footer=True,
            pos_receipt_header='Welcome to Design Shop',
            pos_receipt_footer='Returns within 30 days',
        )
        html = str(settings.pos_receipt_design_preview)
        self.assertIn('Welcome to Design Shop', html)
        self.assertIn('Returns within 30 days', html)


@tagged('post_install', '-at_install')
class TestReceiptDesignBackendReceipt(TestPoSCommon):
    """Receipts generated by the server (sent by email, printed from the backend) follow the design."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.config = cls.basic_config
        cls.product = cls.create_product('Design Lamp', cls.categ_basic, 10.0, 5.0)
        cls.product.default_code = 'LAMP-01'

    def setUp(self):
        super().setUp()
        self.open_new_session()

    def _order(self):
        data = self.create_ui_order_data([(self.product, 2)])
        order_id = self.env['pos.order'].sync_from_ui([data])['pos.order'][0]['id']
        return self.env['pos.order'].browse(order_id)

    def test_backend_receipt_compact(self):
        self.config.write({
            'receipt_design_layout': 'compact',
            'receipt_design_product_code': True,
            'receipt_design_qr_mode': 'order',
        })
        order = self._order()
        design = order.order_receipt_generate_data()['extra_data']['receipt_design']
        self.assertEqual(design['layout'], 'compact')
        self.assertTrue(design['qr_src'].startswith('data:image/png;base64,'))
        html = str(order.order_receipt_generate_html())
        self.assertIn('prd-layout-compact', receipt_classes(html))
        self.assertIn('[LAMP-01]', html)
        self.assertIn('class="prd-qr-image"', html)

    def test_backend_receipt_standard_unchanged(self):
        """Standard layout: same HTML as without the module's data."""
        self.config.write({'receipt_design_product_code': True, 'receipt_design_qr_mode': 'order'})
        order = self._order()
        data = order.order_receipt_generate_data()
        self.assertFalse(data['extra_data']['receipt_design'])
        html = str(order.order_receipt_generate_html())
        self.assertEqual(receipt_classes(html), [])
        self.assertNotIn('[LAMP-01]', html)
        self.assertNotIn('class="prd-', html)
