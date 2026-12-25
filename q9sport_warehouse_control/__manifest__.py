{
    'name': 'Q9SPORT Warehouse Control',
    'version': '20.0.1.1.16',
    'category': 'Inventory/Inventory',
    'summary': 'Read-only employee physical inventory and internal transfer receipt approval',
    'author': 'Q9SPORT',
    'license': 'LGPL-3',
    'depends': ['base', 'stock', 'hr', 'pos_hr', 'pos_delivery_driver'],
    'data': [
        'security/ir.access.csv',
        'views/warehouse_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'q9sport_warehouse_control/static/src/js/warehouse_portal.js',
            'q9sport_warehouse_control/static/src/xml/warehouse_portal.xml',
            'q9sport_warehouse_control/static/src/scss/warehouse.scss',
        ],
    },
    'images': ['static/description/icon.png'],
    'application': True,
    'installable': True,
}
