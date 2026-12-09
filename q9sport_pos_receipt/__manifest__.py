# -*- coding: utf-8 -*-
{
    "name": "Q9SPORT POS Receipt",
    "version": "20.0.1.0.0",
    "category": "Sales/Point of Sale",
    "summary": "Q9SPORT bilingual default POS receipt for Odoo 20",
    "depends": ["point_of_sale"],
    "data": [
        "views/q9_receipt_templates.xml",
    ],
    "assets": {
        "point_of_sale._assets_pos": [
            "q9sport_pos_receipt/static/src/css/q9_receipt.css",
        ],
    },
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
