# Copyright 2021 Creu Blanca
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    equipment_request_id = fields.Many2one(
        "hr.personal.equipment.request",
        compute="_compute_equipment_request_id",
        store=True,
    )

    @api.depends(
        "move_ids.personal_equipment_id.equipment_request_id",
        "move_ids.reference_ids.equipment_request_id",
    )
    def _compute_equipment_request_id(self):
        for picking in self:
            moves = picking.move_ids
            # the moves of the previous steps are only linked by their reference
            requests = (
                moves.personal_equipment_id.equipment_request_id
                or moves.reference_ids.equipment_request_id
            )
            picking.equipment_request_id = requests[:1]

    def _personal_equipment_auto_validate(self):
        """Validate the personal equipment transfers whose products are all
        reserved; the other ones are left to be validated by hand."""
        for picking in self:
            moves = picking.move_ids
            if any(m.state != "assigned" or m.has_tracking != "none" for m in moves):
                continue
            moves.picked = True
            try:
                with self.env.cr.savepoint():
                    picking.with_context(skip_sms=True).button_validate()
            except UserError:
                # e.g. an extra check prevents validating it automatically
                continue

    def _action_done(self):
        res = super()._action_done()
        for picking in self.filtered("equipment_request_id"):
            products = picking.move_ids.filtered(lambda m: m.state == "done").product_id
            picking.equipment_request_id.sudo().line_ids.filtered(
                lambda line, products=products: (
                    line.product_id in products
                    and line.qty_delivered
                    and line.quantity <= line.qty_delivered
                )
            ).validate_allocation()
        return res
