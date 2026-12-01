{
    'name': 'POS Screensaver | POS Idle Screen Saver',
    'version': '20.0.0.0.7',
    'category': 'Point of Sale',
    'summary': (
        'Custom screensaver image for POS idle screen | POS screensaver | screen saver'
        ' | POS screen saver | customer display | POS advertising | POS idle image'
        " | lock screen image | économiseur d'écran caisse | écran de veille | économiseur d'écran"
        ' | salvapantallas TPV | protector de pantalla | salvapantallas | protetor de tela PDV'
        ' | descanso de tela | protetor de ecrã | Bildschirmschoner Kasse | Bildschirmschoner'
        ' | salvaschermo cassa | salvaschermo | schermbeveiliging kassa | schermbeveiliging'
        ' | заставка кассы | экранная заставка | شاشة التوقف | شاشة توقف نقطة البيع'
        ' | ekran koruyucu | POS ekran koruyucu | स्क्रीनसेवर | पीओएस स्क्रीनसेवर | スクリーンセーバー'
        ' | POS待機画面 | 屏幕保护 | 收银屏保 | 屏保 | kihifadhi skrini | skrini ya kusubiri'
    ),
    'description': """
        Allows uploading a custom image to display on the POS idle/saver screen.
        Configurable per POS from Settings > Point of Sale.
    """,
    'author': 'AminiTech Solutions',
    'website': 'https://aminitechsolutions.com',
    'live_test_url': 'https://demo.aminitechsolutions.com/web',
    'depends': ['point_of_sale'],
    'data': [
        'views/res_config_settings_views.xml',
    ],
    'images': ['static/description/banner.gif'],
    'assets': {
        'point_of_sale._assets_pos': [
            'aminitech_pos_screensaver/static/src/js/saver_screen_patch.js',
            'aminitech_pos_screensaver/static/src/xml/saver_screen.xml',
            'aminitech_pos_screensaver/static/src/css/screensaver.css',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
