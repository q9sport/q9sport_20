# Q9SPORT Warehouse Control — Odoo 20

## Scope
- Employee selects their profile and enters their existing employee PIN.
- The employee sees only warehouses assigned through `hr.employee.assigned_warehouse_ids`.
- Physical inventory is read-only and grouped by product and warehouse, showing on-hand, reserved, and available quantities.
- The only employee action is approving an eligible **internal transfer** (including Draft, Confirmed, Waiting, and Ready transfers) addressed to any internal location under one of their assigned warehouses. Approval records the employee and timestamp.
- The portal validates eligible transfers using sudo only after checking that the destination belongs to one of the authenticated employee’s assigned warehouse location trees. It does not edit stock quantities manually or create inventory adjustments.
- Odoo users 2 and 7 can view all warehouses; employee approvals still require employee PIN login.

## Dependencies
`base`, `stock`, `hr`, `pos_hr`, `pos_delivery_driver`.

## Upgrade
Upload this addon to the custom addons path, update the Apps list, then upgrade `q9sport_warehouse_control`.

- Physical inventory reads internal quants under every assigned warehouse view-location tree and displays the actual BIN/location per product.
- Odoo 20 compatible stock move access uses `stock.picking.move_ids` and the product's `uom_id` instead of removed legacy fields.
