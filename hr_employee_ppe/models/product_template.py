# Copyright 2020 Escodoo
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ProductTemplate(models.Model):
    _name = "product.template"
    _inherit = ["product.template"]

    is_ppe = fields.Boolean(default=False)
    indications = fields.Text(
        help="Situations in which the employee should use this equipment. Only for ppe",
    )
    expirable_ppe = fields.Boolean(
        help="Select this option if the PPE has expiry date.", default=False
    )
    ppe_duration = fields.Integer(string="PPE duration")
    ppe_interval_type = fields.Selection(
        [
            ("minutes", "Minutes"),
            ("hours", "Hours"),
            ("days", "Days"),
            ("weeks", "Weeks"),
            ("months", "Months"),
            ("years", "Years"),
        ],
        string="Interval Unit",
    )
    ppe_certification = fields.Char(
        string="Certification Number",
        help="Number of the certificate of this PPE, copied to the PPE delivered "
        "to the employees.",
    )
    ppe_certification_expiry_date = fields.Date(
        string="Certification Expiry Date",
        help="Last day of validity of the certificate of this PPE. Once it has "
        "expired, the PPE cannot be delivered unless the Employees settings allow "
        "it.",
    )

    def write(self, vals):
        certification_fields = {"ppe_certification", "ppe_certification_expiry_date"}
        if not certification_fields & vals.keys():
            return super().write(vals)
        old_values = {
            product: (product.ppe_certification, product.ppe_certification_expiry_date)
            for product in self
        }
        res = super().write(vals)
        for product, old_certification in old_values.items():
            product._update_undelivered_ppe_certification(*old_certification)
        return res

    def _update_undelivered_ppe_certification(self, old_number, old_expiry_date):
        """Renew the certification of the PPE that are still to be delivered.

        Delivered PPE keep the certification they were delivered with, and a
        certification typed on the allocation is not overwritten.
        """
        self.ensure_one()
        allocations = (
            self.env["hr.personal.equipment"]
            .sudo()
            .search(
                [
                    ("product_id.product_tmpl_id", "=", self.id),
                    ("state", "in", ["draft", "accepted"]),
                ]
            )
            .filtered(
                lambda a: (a.certification or False) == (old_number or False)
                and a.certification_expiry_date == old_expiry_date
            )
        )
        allocations.write(
            {
                "certification": self.ppe_certification,
                "certification_expiry_date": self.ppe_certification_expiry_date,
            }
        )
