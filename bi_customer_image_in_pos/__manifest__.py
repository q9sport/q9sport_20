# -*- coding: utf-8 -*-
# Part of BrowseInfo. See LICENSE file for full copyright and licensing details.

{
    "name": "Customer Image in POS",
    "version": "20.0.0.1",
    "category": "Point of Sale",
    "summary": "POS show image for customer image in point of sale screen pos customer image for pos partner image point of sale customer image on point of sale screen customer image on pos screen customer image show in pos screen",
    "description": """
		This odoo app add image for customer in point of sale screen, User also can see customer image on point of sale payment screen.
    """,
    "author": "BROWSEINFO",
    "website": "https://www.browseinfo.com/demo-request?app=bi_customer_image_in_pos&version=20&edition=Community",
    "depends": ["point_of_sale"],
    "data": [],
    "assets": {
        "point_of_sale._assets_pos": [
            "bi_customer_image_in_pos/static/src/app/partner_image.js",
            "bi_customer_image_in_pos/static/src/app/image.js",
            "bi_customer_image_in_pos/static/src/app/PaymentScreen.js",
            "bi_customer_image_in_pos/static/src/app/image_view.xml",
        ],
    },
    "demo": [],
    "installable": True,
    "auto_install": False,
    "live_test_url": "https://www.browseinfo.com/demo-request?app=bi_customer_image_in_pos&version=20&edition=Community",
    "images": ["static/description/Banner.gif"],
    "license": "OPL-1",
}
