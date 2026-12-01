# -*- coding: utf-8 -*-

from odoo.tests import tagged
from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon


@tagged('post_install', '-at_install')
class TestReceiptDesignTour(TestPointOfSaleHttpCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['product.template'].create({
            'name': 'Receipt Desk',
            'default_code': 'RD-001',
            'available_in_pos': True,
            'list_price': 10.0,
            'taxes_id': False,
        })

    def test_boxed_receipt(self):
        """A paid order prints the Boxed layout with product code and QR code."""
        self.main_pos_config.write({
            'receipt_design_layout': 'boxed',
            'receipt_design_logo_size': 'large',
            'receipt_design_show_cashier': False,
            'receipt_design_product_code': True,
            'receipt_design_qr_mode': 'url',
            'receipt_design_qr_url': 'https://shop.example.com/review?ref={order}',
            'receipt_design_qr_caption': 'Scan to rate us',
        })
        self.start_pos_tour('PosReceiptDesignBoxedTour')

    def test_standard_receipt_untouched(self):
        """With the Standard layout the options are ignored and the receipt of Odoo is printed."""
        self.main_pos_config.write({
            'receipt_design_layout': 'standard',
            'receipt_design_product_code': True,
            'receipt_design_qr_mode': 'order',
        })
        self.start_pos_tour('PosReceiptDesignStandardTour')
