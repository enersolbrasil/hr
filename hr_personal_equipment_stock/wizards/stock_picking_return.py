# Copyright 2026 Enersol Brasil
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import models


class StockReturnPicking(models.TransientModel):
    _inherit = "stock.return.picking"

    def _get_proc_values(self, line):
        # keep the link with the allocation on the products sent in exchange
        values = super()._get_proc_values(line)
        values["personal_equipment_id"] = line.move_id.personal_equipment_id.id
        return values
