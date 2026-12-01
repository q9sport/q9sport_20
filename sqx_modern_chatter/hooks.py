def uninstall_hook(env):
    """Leaves no data behind: the settings are removed. The pins stay, since
    Odoo pins the chatter messages itself from version 20."""
    env["ir.config_parameter"].sudo().search([
        ("key", "=like", "sqx_modern_chatter.%"),
    ]).unlink()
