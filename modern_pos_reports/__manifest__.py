{
    "name": "POS Performance Reports",
    "version": "20.0.1.0.0",
    "category": "Point of Sale/Reporting",
    "summary": "Interactive POS sales dashboard with PDF and XLSX exports",
    "description": "Dynamic sales and performance reporting for Odoo 20 Point of Sale.",
    "author": "Q9SPORT",
    "license": "LGPL-3",
    "depends": ["point_of_sale", "web", "hr"],
    "data": [
        "security/ir.access.csv",
        "views/pos_sales_performance_views.xml",
        "report/pos_sales_performance_report.xml",
        "report/pos_sales_performance_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "modern_pos_reports/static/src/js/pos_sales_performance.js",
            "modern_pos_reports/static/src/xml/pos_sales_performance.xml",
            "modern_pos_reports/static/src/scss/pos_sales_performance.scss",
        ],
    },
    "installable": True,
    "application": True,
}
