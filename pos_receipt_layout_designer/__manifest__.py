# -*- coding: utf-8 -*-
{
    'name': 'POS Receipt Designer',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': """Choose a receipt layout per point of sale, tune it with a live preview and print a QR code
    POS Receipt Layout, Receipt Design, Compact Receipt, Boxed Receipt, Receipt QR Code, Receipt Logo Size,
    Receipt Product Code, Hide Receipt Discount, Receipt Font Size, Receipt Preview
    --------
    Custom Receipts For POS, POS Receipt Design, POS Receipt Pro, POS Receipt QR Code, POS Advanced Custom QR Code,
    POS ESC/POS Print Agent, POS All In One ESC/POS Printer, Point of Sale Retail Shop, Point Of Sale Kitchen Screen
    Odoo 20 Community and Enterprise
    """,
    'description': """
POS Receipt Designer
====================
Every point of sale prints the same receipt layout in Odoo. This module adds a Receipt Design block to the
Point of Sale settings: pick Standard, Compact or Boxed for each point of sale, choose what is printed and
see the result on a sample receipt before you save.

Features
--------
* Three layouts per point of sale: Standard (the Odoo receipt, unchanged), Compact and Boxed
* Logo on or off, in three sizes
* Font size small, normal or large
* Product codes under each line
* Hide line discounts and the total discount
* Hide the customer details or the cashier name
* QR code at the bottom: the order reference, or your own URL with an {order} placeholder, plus a caption
* Live preview in the settings, rendered with a sample order
* Header and footer texts of Odoo are kept
    """,
    'author': 'Awins',
    'support': 'odoo.expert.111@gmail.com',
    'depends': [
        'point_of_sale',
    ],
    'data': [
        'views/receipt_design_templates.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'pos_receipt_layout_designer/static/src/app/**/*',
        ],
        'web.assets_backend': [
            'pos_receipt_layout_designer/static/src/scss/receipt_design_preview.scss',
        ],
        'web.assets_tests': [
            'pos_receipt_layout_designer/static/tests/tours/**/*',
        ],
    },
    'images': [
        'static/description/banner.gif',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
    'license': 'LGPL-3',
}
