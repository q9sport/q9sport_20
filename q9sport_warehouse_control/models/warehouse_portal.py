import hashlib
import hmac
import secrets
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields, models, _
from odoo.exceptions import AccessError, UserError


ADMIN_USER_IDS = (2, 7)
SESSION_MINUTES = 30


class Q9WarehousePortalSession(models.TransientModel):
    _name = 'q9.warehouse.portal.session'
    _description = 'Q9SPORT Warehouse Portal Session'

    token_hash = fields.Char(required=True, readonly=True)
    employee_id = fields.Many2one('hr.employee', required=True, readonly=True)
    expires_at = fields.Datetime(required=True, readonly=True)


class Q9WarehousePortal(models.Model):
    _name = 'q9.warehouse.portal'
    _description = 'Q9SPORT Warehouse Portal Service'

    @api.model
    def get_bootstrap(self):
        employees = self.env['hr.employee'].sudo().search_read(
            [('active', '=', True), ('assigned_warehouse_ids', '!=', False)],
            ['name'], order='name asc'
        )
        if self.env.uid in ADMIN_USER_IDS:
            return {
                'is_admin': True,
                'employees': employees,
                'dashboard': self._dashboard_data(None),
            }
        return {'is_admin': False, 'employees': employees}

    @api.model
    def authenticate_employee(self, employee_id, pin):
        if not isinstance(pin, str) or not pin.strip():
            raise AccessError(_('Please enter the employee PIN.'))
        try:
            employee_id = int(employee_id)
        except (TypeError, ValueError):
            raise AccessError(_('Please select a valid employee.'))

        employee = self.env['hr.employee'].sudo().browse(employee_id).exists()
        if not employee or not employee.active:
            raise AccessError(_('Invalid employee or PIN.'))
        if not employee.assigned_warehouse_ids:
            raise AccessError(_('No warehouse is assigned to this employee.'))

        stored_pin = employee.pin or ''
        if not stored_pin or not hmac.compare_digest(str(stored_pin), pin.strip()):
            raise AccessError(_('Invalid employee or PIN.'))

        token = secrets.token_urlsafe(32)
        self.env['q9.warehouse.portal.session'].sudo().create({
            'token_hash': hashlib.sha256(token.encode()).hexdigest(),
            'employee_id': employee.id,
            'expires_at': fields.Datetime.now() + timedelta(minutes=SESSION_MINUTES),
        })
        return {
            'token': token,
            'employee_name': employee.name,
            'dashboard': self._dashboard_data(employee),
        }

    def _get_employee_from_token(self, token):
        if not isinstance(token, str) or not token:
            raise AccessError(_('Your session has expired. Please sign in again.'))
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        session = self.env['q9.warehouse.portal.session'].sudo().search([
            ('token_hash', '=', token_hash),
            ('expires_at', '>', fields.Datetime.now()),
        ], limit=1)
        employee = session.employee_id if session else self.env['hr.employee']
        if not employee or not employee.active or not employee.assigned_warehouse_ids:
            raise AccessError(_('Your session has expired. Please sign in again.'))
        return employee

    @api.model
    def get_dashboard(self, token):
        if self.env.uid in ADMIN_USER_IDS and not token:
            return self._dashboard_data(None)
        return self._dashboard_data(self._get_employee_from_token(token))

    @api.model
    def acknowledge_transfer(self, token, picking_id):
        """The authenticated warehouse employee receives and validates an internal transfer."""
        employee = self._get_employee_from_token(token)
        try:
            picking_id = int(picking_id)
        except (TypeError, ValueError):
            raise UserError(_('Invalid transfer reference.'))

        picking = self.env['stock.picking'].sudo().browse(picking_id).exists()
        if not picking:
            raise UserError(_('The transfer could not be found.'))
        if picking.picking_type_code != 'internal':
            raise UserError(_('Only internal transfers can be received here.'))

        # Do not rely on location_dest_id.warehouse_id: child locations inside a
        # warehouse may not carry that direct relation. Match the destination
        # against the complete location tree of every warehouse assigned to
        # the authenticated employee.
        assigned_warehouses = employee.assigned_warehouse_ids.sudo().filtered(
            lambda warehouse: warehouse.view_location_id
        )
        assigned_view_location_ids = assigned_warehouses.mapped('view_location_id').ids
        destination_location = picking.location_dest_id.sudo()
        destination_in_assigned_tree = bool(assigned_view_location_ids) and bool(
            self.env['stock.location'].sudo().search_count([
                ('id', '=', destination_location.id),
                ('id', 'child_of', assigned_view_location_ids),
            ])
        )
        if not destination_in_assigned_tree:
            raise AccessError(_('This transfer is not addressed to any location inside your assigned warehouse(s).'))
        if picking.q9_received_by_employee_id:
            raise UserError(_('This transfer has already been received and approved.'))
        if picking.state == 'done':
            raise UserError(_('This transfer is already validated in Inventory.'))
        # All stock workflow operations run with sudo after employee and
        # destination-warehouse authorization has been verified above.
        picking = picking.sudo()
        if picking.state == 'draft':
            # Confirm a draft internal transfer before attempting reservation.
            picking.action_confirm()
        if picking.state not in ('confirmed', 'waiting', 'assigned'):
            raise UserError(_('This transfer cannot be received in its current state.'))

        # Reserve stock as superuser; this does not bypass real stock availability.
        picking.action_assign()
        if picking.state != 'assigned':
            raise UserError(_('The transfer could not be reserved. Please ask the sending warehouse to check stock availability.'))

        # Treat the reserved quantities as the received quantities.
        for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
            lines = move.move_line_ids
            if not lines:
                raise UserError(_('A product has no reserved operation line. Please check the transfer in Inventory.'))
            for line in lines:
                reserved = (line.reserved_uom_qty if 'reserved_uom_qty' in line._fields
                            else (line.quantity if 'quantity' in line._fields else 0.0))
                if reserved <= 0:
                    raise UserError(_('Some products are not reserved. Please check availability before receiving.'))
                vals = {}
                if 'quantity' in line._fields:
                    vals['quantity'] = reserved
                if 'picked' in line._fields:
                    vals['picked'] = True
                if vals:
                    line.write(vals)
            if 'picked' in move._fields:
                move.picked = True

        # Never silently validate a partial receipt.
        for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
            if move.quantity + 1e-6 < move.product_uom_qty:
                raise UserError(_(
                    'The reserved quantity for %(product)s is less than the requested quantity. The transfer was not received.',
                    product=move.product_id.display_name,
                ))

        # Some Q9SPORT stock-approval extensions block button_validate and
        # _action_done until approval_state == "approved". sudo() alone does
        # not change that business state, so approve it explicitly as the
        # system user after the employee/warehouse checks above.
        approval_vals = {}
        if 'approval_state' in picking._fields:
            approval_vals['approval_state'] = 'approved'
        if 'approved_by' in picking._fields:
            approval_vals['approved_by'] = SUPERUSER_ID
        if 'approval_date' in picking._fields:
            approval_vals['approval_date'] = fields.Datetime.now()
        if 'rejected_by' in picking._fields:
            approval_vals['rejected_by'] = False
        if 'rejection_date' in picking._fields:
            approval_vals['rejection_date'] = False
        if 'rejection_reason' in picking._fields:
            approval_vals['rejection_reason'] = False
        if approval_vals:
            # This is a system workflow write, not a write by the logged-in
            # employee. The actual receiving employee is recorded below.
            picking.sudo().write(approval_vals)

        picking.with_context(
            skip_immediate=True,
            skip_backorder=True,
        ).button_validate()
        if picking.state != 'done':
            raise UserError(_('Odoo did not complete the receipt. Please review the transfer in Inventory.'))

        picking.write({
            'q9_received_by_employee_id': employee.id,
            'q9_received_at': fields.Datetime.now(),
        })
        return {'success': True, 'employee_name': employee.name, 'picking_name': picking.name}

    @api.model
    def logout_employee(self, token):
        if isinstance(token, str) and token:
            token_hash = hashlib.sha256(token.encode()).hexdigest()
            self.env['q9.warehouse.portal.session'].sudo().search([
                ('token_hash', '=', token_hash),
            ]).unlink()
        return True

    @api.model
    def get_inventory_page(self, token=None, offset=0, limit=80, search_term='', warehouse_id=False, location_id=False):
        """Server-side inventory paging for large warehouses (6,000+ products)."""
        if self.env.uid in ADMIN_USER_IDS and not token:
            employee = None
        else:
            employee = self._get_employee_from_token(token)
        Warehouse = self.env['stock.warehouse'].sudo()
        Quant = self.env['stock.quant'].sudo()
        warehouses = employee.assigned_warehouse_ids.sudo() if employee else Warehouse.search([])
        if warehouse_id:
            try:
                warehouse_id = int(warehouse_id)
            except (TypeError, ValueError):
                warehouse_id = 0
            if warehouse_id not in warehouses.ids:
                raise AccessError(_('You cannot view this warehouse.'))
            warehouses = warehouses.filtered(lambda w: w.id == warehouse_id)
        domain = [('location_id.usage', '=', 'internal'), ('quantity', '!=', 0),
                  ('location_id', 'child_of', warehouses.mapped('view_location_id').ids)]
        if location_id:
            try:
                location_id = int(location_id)
            except (TypeError, ValueError):
                location_id = 0
            valid_location = self.env['stock.location'].sudo().search_count([
                ('id', '=', location_id), ('id', 'child_of', warehouses.mapped('view_location_id').ids),
                ('usage', '=', 'internal')])
            if not valid_location:
                raise AccessError(_('You cannot filter by this location.'))
            domain.append(('location_id', '=', location_id))
        term = (search_term or '').strip()
        if term:
            domain += ['|', '|', '|', ('product_id.name', 'ilike', term),
                       ('product_id.default_code', 'ilike', term), ('product_id.barcode', 'ilike', term),
                       ('location_id.complete_name', 'ilike', term)]
        try:
            offset = max(0, int(offset))
            limit = min(120, max(1, int(limit)))
        except (TypeError, ValueError):
            offset, limit = 0, 80
        total = Quant.search_count(domain)
        quants = Quant.search(domain, order='product_id, location_id, id', offset=offset, limit=limit)
        rows = []
        warehouse_by_location = {}
        for warehouse in warehouses:
            for location in self.env['stock.location'].sudo().search([
                ('id', 'child_of', warehouse.view_location_id.id), ('usage', '=', 'internal')
            ]):
                warehouse_by_location[location.id] = warehouse
        for quant in quants:
            warehouse = warehouse_by_location.get(quant.location_id.id)
            if not warehouse:
                continue
            rows.append({
                'row_id': quant.id,
                'product_id': quant.product_id.id,
                'product_name': quant.product_id.display_name,
                'product_image_url': f'/web/image/product.product/{quant.product_id.id}/image_128',
                'uom_name': quant.product_id.uom_id.name or '',
                'warehouse_id': warehouse.id,
                'warehouse_name': warehouse.display_name,
                'quantity': quant.quantity,
                'reserved_quantity': quant.reserved_quantity,
                'available_quantity': quant.quantity - quant.reserved_quantity,
                'location_id': quant.location_id.id,
                'location_name': quant.location_id.complete_name or quant.location_id.display_name,
            })
        return {'rows': rows, 'total': total, 'offset': offset, 'limit': limit,
                'has_more': offset + len(quants) < total}

    @api.model
    def _dashboard_data(self, employee):
        Warehouse = self.env['stock.warehouse'].sudo()
        Quant = self.env['stock.quant'].sudo()
        Picking = self.env['stock.picking'].sudo()

        warehouses = employee.assigned_warehouse_ids.sudo() if employee else Warehouse.search([])
        warehouse_ids = warehouses.ids
        if not warehouse_ids:
            return {
                'warehouses': [], 'physical_inventory': [], 'product_count': 0,
                'pending_transfers': [], 'pending_transfer_count': 0,
            }

        # Find quants by the warehouse view-location tree. Do not depend on
        # location.warehouse_id: child BIN locations are not always populated
        # with that related warehouse field in customized databases.
        grouped = {}
        for warehouse in warehouses.filtered(lambda w: w.view_location_id):
            quant_domain = [
                ('location_id', 'child_of', warehouse.view_location_id.id),
                ('location_id.usage', '=', 'internal'),
                ('quantity', '!=', 0),
            ]
            quants = Quant.search(quant_domain, order='product_id, location_id', limit=80)
            for quant in quants:
                key = (quant.product_id.id, warehouse.id)
                if key not in grouped:
                    grouped[key] = {
                        'product_id': quant.product_id.id,
                        'product_name': quant.product_id.display_name,
                        'product_image_url': f'/web/image/product.product/{quant.product_id.id}/image_128',
                        'uom_name': quant.product_id.uom_id.name or '',
                        'warehouse_id': warehouse.id,
                        'warehouse_name': warehouse.display_name,
                        'quantity': 0.0,
                        'reserved_quantity': 0.0,
                        'bins': {},
                    }
                row = grouped[key]
                row['quantity'] += quant.quantity
                row['reserved_quantity'] += quant.reserved_quantity
                bin_key = quant.location_id.id
                if bin_key not in row['bins']:
                    row['bins'][bin_key] = {
                        'location_id': bin_key,
                        'location_name': quant.location_id.complete_name or quant.location_id.display_name,
                        'quantity': 0.0,
                        'reserved_quantity': 0.0,
                    }
                row['bins'][bin_key]['quantity'] += quant.quantity
                row['bins'][bin_key]['reserved_quantity'] += quant.reserved_quantity
        for row in grouped.values():
            row['bins'] = sorted(row['bins'].values(), key=lambda bin_row: bin_row['location_name'])

        physical_inventory = sorted(
            grouped.values(), key=lambda row: (row['warehouse_name'], row['product_name'])
        )
        # Match every destination location inside each assigned warehouse tree.
        # This includes Stock, Stock/Doha Mall, and any other child locations.
        destination_view_location_ids = warehouses.mapped('view_location_id').ids
        destination_domain = (
            [('location_dest_id', 'child_of', destination_view_location_ids)]
            if destination_view_location_ids else [('id', '=', 0)]
        )
        transfer_domain = [
            ('picking_type_code', '=', 'internal'),
            *destination_domain,
            ('state', 'in', ('draft', 'confirmed', 'waiting', 'assigned')),
            ('q9_received_by_employee_id', '=', False),
        ]
        pending_records = Picking.search(
            transfer_domain, order='scheduled_date desc, id desc', limit=500,
        )
        pending_transfers = []
        for picking in pending_records:
            transfer_products = []
            for move in picking.move_ids:
                if not move.product_id:
                    continue
                # Show planned quantity while the transfer is ready but not yet validated.
                done_qty = move.product_uom_qty
                if not done_qty:
                    continue
                transfer_products.append({
                    'product_id': move.product_id.id,
                    'product_name': move.product_id.display_name,
                    'product_image_url': f'/web/image/product.product/{move.product_id.id}/image_128',
                    'quantity': done_qty,
                    'uom_name': move.product_id.uom_id.name or '',
                })
            pending_transfers.append({
                'id': picking.id,
                'name': picking.name,
                'picking_type_name': picking.picking_type_id.display_name,
                'destination_name': picking.location_dest_id.display_name,
                'origin': picking.origin or '',
                'date_done': fields.Datetime.to_string(picking.scheduled_date) if picking.scheduled_date else False,
                'state': dict(picking._fields['state'].selection).get(picking.state, picking.state),
                'products': transfer_products,
            })
        return {
            'warehouses': [{'id': w.id, 'name': w.display_name} for w in warehouses],
            'physical_inventory': physical_inventory,
            'product_count': len({row['product_id'] for row in physical_inventory}),
            'pending_transfers': pending_transfers,
            'pending_transfer_count': len(pending_transfers),
        }
