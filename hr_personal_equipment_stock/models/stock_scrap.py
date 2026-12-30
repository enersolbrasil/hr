# Copyright 2026 Enersol Brasil
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import models


class StockScrap(models.Model):
    _inherit = "stock.scrap"

    def _prepare_move_values(self):
        values = super()._prepare_move_values()
        values["personal_equipment_id"] = self._get_scrapped_personal_equipment().id
        return values

    def _get_scrapped_personal_equipment(self):
        """Allocation of the equipment scrapped from its delivery transfer."""
        self.ensure_one()
        moves = self.picking_id.move_ids.filtered(
            lambda move: (
                move.state == "done"
                and move.product_id == self.product_id
                and move.personal_equipment_id
                and not move._is_personal_equipment_return()
                # the equipment is scrapped from the place where it was delivered
                and self.location_id._child_of(move.location_dest_id)
                and (not self.lot_id or self.lot_id in move.move_line_ids.lot_id)
            )
        )
        allocations = moves.sudo().personal_equipment_id
        # the same product can be in several lines of the request
        enough = allocations.filtered(
            lambda a: (
                a.product_uom_id._compute_quantity(a.qty_delivered, self.product_uom_id)
                >= self.scrap_qty
            )
        )
        return (enough or allocations)[:1]
