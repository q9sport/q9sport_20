{
    'name': 'Q9SPORT POS Automatic Pricelist Sync',
    'version': '20.0.1.0.0',
    'category': 'Point of Sale',
    'summary': 'Automatically synchronize compatible pricelists across POS configurations',
    'author': 'Q9SPORT',
    'license': 'LGPL-3',
    'depends': [
        'point_of_sale',
        'product',
    ],
    'data': [],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
}
