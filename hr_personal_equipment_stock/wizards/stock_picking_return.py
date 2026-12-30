# Copyright 2026 Enersol Brasil
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command, models


class StockReturnPicking(models.TransientModel):
    _inherit = "stock.return.picking"

    def _get_proc_values(self, line):
        # keep the link with the allocation on the products sent in exchange
        values = super()._get_proc_values(line)
        values["personal_equipment_id"] = line.move_id.personal_equipment_id.id
        return values

    def action_create_exchanges(self):
        lines = self.product_return_moves.filtered(
            lambda line: line.move_id and not line.uom_id.is_zero(line.quantity)
        )
        allocations = lines.move_id.sudo().personal_equipment_id
        # Without procurement rules, the exchange is another direct transfer. The
        # equipment comes from the employee, so this is never a receipt.
        if (
            not lines
            or any(not line.move_id.personal_equipment_id for line in lines)
            or any(
                not allocation._get_company().personal_equipment_picking_type_id
                for allocation in allocations
            )
        ):
            return super().action_create_exchanges()
        action = self.action_create_returns()
        for request in allocations.equipment_request_id:
            self._create_personal_equipment_exchange(
                lines.filtered(
                    lambda line, request=request: (
                        line.move_id.sudo().personal_equipment_id.equipment_request_id
                        == request
                    )
                )
            )
        return action

    def _create_personal_equipment_exchange(self, lines):
        """Transfer the products sent in exchange. It is left to be validated by
        hand, because the return is not done yet."""
        allocations = lines.move_id.sudo().personal_equipment_id
        values = allocations._prepare_personal_equipment_picking_vals()
        values["move_ids"] = [
            Command.create(
                {
                    **line.move_id.sudo().personal_equipment_id._prepare_personal_equipment_move_vals(),
                    "product_id": line.product_id.id,
                    "product_uom_qty": line.quantity,
                    "product_uom": line.uom_id.id,
                }
            )
            for line in lines
        ]
        picking = self.env["stock.picking"].sudo().create(values)
        picking.action_confirm()
        picking.action_assign()
        return picking
