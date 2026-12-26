POS Delivery Driver Management - Odoo 20

Fix in this build:
- Uses Owl 3 proxy reactivity (Odoo 20); removed the unsupported useState API from POS components.
- The popup is triggered automatically when a product whose name contains the standalone word "Delivery" is added.
- No separate Delivery control button is included in the POS assets.

Install by replacing the module folder, committing/pushing, upgrading the module, then opening POS with a fresh asset reload.
