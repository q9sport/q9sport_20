{
    "name": "Chatter Filter and Search: Threads, Pins, Reminders and Position",
    "version": "20.0.1.1.0",
    "summary": "Chatter filter and search: search as you type, filter log notes, emails and system "
    "logs by type, author, date or changed field, reply in threads, pin messages, get reminded, "
    "export to CSV, and put the chatter on the side, below the form, or hide it.",
    "description": "Modern chatter for every Odoo record: filter notes, emails and system logs by type, "
    "author, date, mention or changed field, and search them as you type, authors, file names and "
    "field changes included. Replies are grouped in threads, key messages are pinned for the team, "
    "reminders become activities. Each user chooses the chatter position, width and full screen "
    "mode, and hides it in one click. Nothing leaves your server.",
    "author": "SHARQIX Apps",
    "website": "https://sharqix.com",
    "support": "support@sharqix.com",
    "live_test_url": "https://sharqix.com/demo?app=sqx_modern_chatter&version=20.0&utm_source=odoo_apps",
    "license": "LGPL-3",
    "category": "Productivity/Discuss",
    "depends": ["mail"],
    "uninstall_hook": "uninstall_hook",
    "data": [
        "security/ir.access.csv",
        "data/ir_config_parameter_data.xml",
        "views/res_config_settings_views.xml",
        "views/res_users_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "sqx_modern_chatter/static/src/**/*",
        ],
        "web.assets_tests": [
            "sqx_modern_chatter/static/tests/tours/**/*",
        ],
    },
    "images": ["static/description/banner.gif"],
    "installable": True,
    "application": False,
}
