# Copyright 2021 Creu Blanca
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class StockMove(models.Model):
    _inherit = "stock.move"
    personal_equipment_id = fields.Many2one(
        "hr.personal.equipment", "Employee Personal Equipment"
    )

    @api.model
    def _prepare_merge_moves_distinct_fields(self):
        distinct_fields = super()._prepare_merge_moves_distinct_fields()
        distinct_fields.append("personal_equipment_id")
        return distinct_fields

    def _is_personal_equipment_return(self):
        """Whether the move takes delivered equipment from the employee, because
        it was returned or scrapped.

        The return of a return delivers the equipment again.
        """
        self.ensure_one()
        if self.scrap_id:
            return True
        is_return = False
        origin = self.origin_returned_move_id
        while origin:
            is_return = not is_return
            origin = origin.origin_returned_move_id
        return is_return

    def _action_done(self, cancel_backorder=False):
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        # the scrap moves are not always part of the result
        (self | moves).sudo().personal_equipment_id._expire_returned_allocations()
        return moves

    def _action_cancel(self):
        res = super()._action_cancel()
        for allocation in self.sudo().personal_equipment_id:
            if allocation.qty_delivered:
                allocation.state = "valid"
            elif allocation._get_delivery_moves():
                # everything was returned and the exchange is cancelled
                allocation._expire_returned_allocations()
            else:
                allocation.state = "cancelled"
        return res
