# Copyright 2021 Creu Blanca
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class HrPersonalEquipment(models.Model):
    _inherit = "hr.personal.equipment"

    location_id = fields.Many2one(related="equipment_request_id.location_id")
    procurement_group_id = fields.Many2one(
        "stock.reference",
        "Stock Reference",
        readonly=True,
        help="Reference linking the stock moves to this equipment request.",
        related="equipment_request_id.procurement_group_id",
    )
    qty_delivered = fields.Float(
        "Delivered Quantity",
        copy=False,
        compute="_compute_qty_delivered",
        compute_sudo=True,
        store=True,
    )
    move_ids = fields.One2many(
        "stock.move", "personal_equipment_id", string="Stock Moves"
    )
    lot_ids = fields.Many2many(
        "stock.lot",
        string="Lots/Serial Numbers",
        compute="_compute_lot_ids",
        compute_sudo=True,
        groups="stock.group_stock_user",
    )
    skip_procurement = fields.Boolean(compute="_compute_skip_procurement")

    @api.depends("state", "product_id", "product_id.type")
    def _compute_skip_procurement(self):
        for record in self:
            record.skip_procurement = record._skip_procurement()

    def _get_delivery_moves(self):
        """Done moves of the allocation: deliveries, returns and scraps."""
        self.ensure_one()
        return self.move_ids.filtered(
            lambda move: move.state == "done" and move.product_id == self.product_id
        )

    @api.depends(
        "move_ids.state",
        "move_ids.quantity",
        "move_ids.product_uom",
        "move_ids.origin_returned_move_id",
        "move_ids.scrap_id",
    )
    def _compute_qty_delivered(self):
        for line in self:
            qty = 0.0
            for move in line._get_delivery_moves():
                moved_qty = move.product_uom._compute_quantity(
                    move.quantity, line.product_uom_id
                )
                qty += -moved_qty if move._is_personal_equipment_return() else moved_qty
            line.qty_delivered = qty

    @api.depends(
        "move_ids.state",
        "move_ids.origin_returned_move_id",
        "move_ids.scrap_id",
        "move_ids.move_line_ids.lot_id",
        "move_ids.move_line_ids.quantity_product_uom",
    )
    def _compute_lot_ids(self):
        for line in self:
            qty_by_lot = defaultdict(float)
            for move in line._get_delivery_moves():
                sign = -1 if move._is_personal_equipment_return() else 1
                for move_line in move.move_line_ids.filtered("lot_id"):
                    qty_by_lot[move_line.lot_id] += (
                        sign * move_line.quantity_product_uom
                    )
            uom = line.product_id.uom_id
            line.lot_ids = self.env["stock.lot"].union(
                *(lot for lot, qty in qty_by_lot.items() if uom.compare(qty, 0) > 0)
            )

    def _expire_returned_allocations(self):
        """Expire the allocations whose equipment was all returned or scrapped,
        unless another delivery, such as an exchange, is still pending."""
        for allocation in self.filtered(lambda a: a.state == "valid"):
            pending = allocation.move_ids.filtered(
                lambda move: (
                    move.state not in ("done", "cancel")
                    and not move._is_personal_equipment_return()
                )
            )
            if (
                not pending
                and allocation._get_delivery_moves()
                and allocation.product_uom_id.compare(allocation.qty_delivered, 0) <= 0
            ):
                allocation.state = "expired"

    def _skip_procurement(self):
        return self.product_id.type == "service"

    def _prepare_procurement_values(self):
        """Prepare specific key for moves or other components that
        will be created from a procurement rule
        coming from a stock request. This method could be override
        in order to add other custom key that could be used in
        move/po creation.
        """
        return {
            "reference_ids": self.procurement_group_id,
            "partner_id": self.employee_id.user_id.partner_id.id,
            "personal_equipment_id": self.id,
        }

    def _get_company(self):
        return self.employee_id.company_id or self.env.company

    def _action_launch_procurement_rule(self):
        """
        Run the stock rules with the values of the allocations, which create
        transfers, purchases or productions depending on the rule found for each
        product.

        When the company of the employee has an operation type for personal
        equipment, the allocations are delivered with a transfer of that type
        instead.
        """
        transferred = self.filtered(
            lambda a: (
                not a.skip_procurement
                and a._get_company().personal_equipment_picking_type_id
            )
        )
        transferred._create_personal_equipment_transfers()
        errors = []
        for allocation in self - transferred:
            if allocation.skip_procurement:
                continue

            values = allocation._prepare_procurement_values()
            try:
                # We launch with sudo because potentially we could create
                # objects that the user is not authorized to create, such
                # as PO.
                procurement = self.env["stock.rule"].Procurement(
                    allocation.product_id,
                    allocation.quantity,
                    allocation.product_uom_id,
                    allocation.location_id,
                    allocation.equipment_request_id.name,
                    allocation.equipment_request_id.name,
                    allocation._get_company(),
                    values,
                )
                self.env["stock.rule"].sudo().run([procurement])
            except UserError as error:
                errors.append(error.args[0])
        if errors:
            raise UserError("\n".join(errors))
        return True

    def _create_personal_equipment_transfers(self):
        """Deliver the allocations with one transfer per request, from the
        default source location of the operation type to the request location.
        """
        pickings = self.env["stock.picking"]
        for request in self.equipment_request_id:
            allocations = self.filtered(
                lambda a, request=request: a.equipment_request_id == request
            )
            company = allocations[:1]._get_company()
            # We create the transfers with sudo, like the procurement rules,
            # because the user accepting the request may not be a stock user.
            picking = (
                self.env["stock.picking"]
                .sudo()
                .create(allocations._prepare_personal_equipment_picking_vals())
            )
            picking.action_confirm()
            picking.action_assign()
            if company.personal_equipment_auto_validate:
                picking._personal_equipment_auto_validate()
            pickings |= picking
        return pickings

    def _prepare_personal_equipment_picking_vals(self):
        """Values of the transfer delivering the allocations of one request."""
        request = self.equipment_request_id
        company = self[:1]._get_company()
        picking_type = company.personal_equipment_picking_type_id
        employee = request.employee_id
        return {
            "picking_type_id": picking_type.id,
            "location_id": picking_type.default_location_src_id.id,
            "location_dest_id": request.location_id.id,
            "partner_id": (employee.user_id.partner_id or employee.work_contact_id).id,
            "origin": request.name,
            "company_id": company.id,
            "move_ids": [
                Command.create(allocation._prepare_personal_equipment_move_vals())
                for allocation in self
            ],
        }

    def _prepare_personal_equipment_move_vals(self):
        self.ensure_one()
        request = self.equipment_request_id
        company = self._get_company()
        picking_type = company.personal_equipment_picking_type_id
        return {
            "product_id": self.product_id.id,
            "product_uom_qty": self.quantity,
            "product_uom": (self.product_uom_id or self.product_id.uom_id).id,
            "location_id": picking_type.default_location_src_id.id,
            "location_dest_id": request.location_id.id,
            "reference_ids": [Command.set(request.procurement_group_id.ids)],
            "personal_equipment_id": self.id,
            "company_id": company.id,
        }

    def _accept_request(self):
        res = super()._accept_request()
        self._action_launch_procurement_rule()
        return res

    def _validate_allocation_vals(self):
        res = super()._validate_allocation_vals()
        if self.skip_procurement:
            res["qty_delivered"] = self.quantity
        return res
