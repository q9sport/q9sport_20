{
    'name': 'Cashier Daily Report',
    'version': '20.0.1.0.4',
    'author': 'Q9SPORT',
    'category': 'Point of Sale',
    'summary': 'Cashier-specific POS report with custom date and time filters, PDF and Excel exports.',
    'depends': ['point_of_sale'],
    'data': [
        'security/ir.access.csv',
        'views/cashier_daily_report_views.xml',
        'report/cashier_daily_report_templates.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
