# Copyright 2018 Brainbean Apps (https://brainbeanapps.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from datetime import date

from odoo import api, fields, models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    first_contract_id = fields.Many2one(
        "hr.version",
        compute="_compute_first_contract_id",
        store=True,
        prefetch=False,
        groups="hr.group_hr_user",
        help="First contract of the employee",
    )
    last_contract_id = fields.Many2one(
        "hr.version",
        compute="_compute_last_contract_id",
        store=True,
        prefetch=False,
        groups="hr.group_hr_user",
        help="Last contract of the employee",
    )
    service_start_date = fields.Date(
        string="Start Date",
        readonly=True,
        related="first_contract_id.contract_date_start",
        prefetch=False,
    )
    service_termination_date = fields.Date(
        string="Termination Date",
        readonly=True,
        related="last_contract_id.contract_date_end",
        prefetch=False,
    )

    def _get_service_contracts(self):
        """Return the versions of the employee that count for its service.

        The contracts are the versions with a contract start date.
        """
        self.ensure_one()
        return self.version_ids.filtered("contract_date_start").filtered_domain(
            self._get_service_contract_domain()
        )

    @api.model
    def _get_service_contract_domain(self):
        """Hook to restrict the contracts that count for the service."""
        return []

    @api.depends(
        "version_ids", "version_ids.active", "version_ids.contract_date_start"
    )
    def _compute_first_contract_id(self):
        # The contracts are read through the prefetched one2many instead of one
        # search per employee
        for employee in self:
            employee.first_contract_id = employee._get_service_contracts().sorted(
                "contract_date_start"
            )[:1]

    @api.depends(
        "version_ids",
        "version_ids.active",
        "version_ids.contract_date_start",
        "version_ids.contract_date_end",
    )
    def _compute_last_contract_id(self):
        for employee in self:
            # Open-ended contracts come first, then the latest end and start dates
            employee.last_contract_id = employee._get_service_contracts().sorted(
                lambda version: (
                    version.contract_date_end or date.max,
                    version.contract_date_start,
                ),
                reverse=True,
            )[:1]

    @api.onchange("service_hire_date")
    def _onchange_service_hire_date(self):  # pragma: no cover
        # Do nothing
        pass
