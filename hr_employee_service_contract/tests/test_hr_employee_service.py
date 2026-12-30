# Copyright 2018 Brainbean Apps (https://brainbeanapps.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestHrEmployeeService(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()

    def _create_employee(self, start, end=False):
        return self.env["hr.employee"].create(
            {
                "name": "Employee",
                "date_version": start,
                "contract_date_start": start,
                "contract_date_end": end,
            }
        )

    def test_closed_contract(self):
        start = self.today - relativedelta(years=3)
        end = self.today - relativedelta(years=1)
        employee = self._create_employee(start, end)
        self.assertEqual(employee.service_start_date, start)
        self.assertEqual(employee.service_termination_date, end)
        self.assertEqual(employee.service_duration_years, 2)

    def test_open_contract(self):
        start = self.today - relativedelta(years=3)
        employee = self._create_employee(start)
        self.assertEqual(employee.service_start_date, start)
        self.assertFalse(employee.service_termination_date)

    def test_closed_and_open_contracts(self):
        start = self.today - relativedelta(years=5)
        employee = self._create_employee(start, self.today - relativedelta(years=1))
        second_start = self.today - relativedelta(months=6)
        version = employee.create_version(
            {
                "date_version": second_start,
                "contract_date_start": second_start,
                "contract_date_end": False,
            }
        )
        self.assertEqual(employee.service_start_date, start)
        self.assertEqual(employee.last_contract_id, version)
        self.assertFalse(employee.service_termination_date)

    def test_fixed_term_contract(self):
        start = self.today - relativedelta(days=10)
        end = self.today + relativedelta(days=80)
        employee = self._create_employee(start, end)
        self.assertEqual(employee.service_termination_date, end)
        self.assertEqual(employee.service_duration, 10)

    def test_new_version_same_contract(self):
        start = self.today - relativedelta(years=3)
        employee = self._create_employee(start)
        employee.create_version({"date_version": self.today - relativedelta(years=1)})
        self.assertEqual(employee.service_start_date, start)
        self.assertFalse(employee.service_termination_date)
        self.assertEqual(employee.service_duration_years, 3)

    def test_contract_dates_changed(self):
        start = self.today - relativedelta(years=3)
        employee = self._create_employee(start)
        end = self.today - relativedelta(days=1)
        employee.version_id.contract_date_end = end
        self.assertEqual(employee.service_termination_date, end)

    def test_without_contract(self):
        employee = self.env["hr.employee"].create(
            {"name": "Employee", "contract_date_start": False}
        )
        self.assertFalse(employee.first_contract_id)
        self.assertFalse(employee.service_start_date)
        self.assertFalse(employee.service_termination_date)

    def test_hr_officer_reads_service(self):
        # the contract dates are only for the managers, the service ones are not
        start = self.today - relativedelta(years=3)
        employee = self._create_employee(start)
        officer = new_test_user(self.env, "service.officer", groups="hr.group_hr_user")
        employee.invalidate_recordset()
        self.assertEqual(employee.with_user(officer).service_start_date, start)

    def test_archived_contract(self):
        employee = self._create_employee(
            self.today - relativedelta(years=5), self.today - relativedelta(years=1)
        )
        old_version = employee.version_id
        second_start = self.today - relativedelta(months=6)
        version = employee.create_version(
            {
                "date_version": second_start,
                "contract_date_start": second_start,
                "contract_date_end": False,
            }
        )
        self.assertEqual(employee.first_contract_id, old_version)
        old_version.active = False
        self.assertEqual(employee.first_contract_id, version)
        self.assertEqual(employee.service_start_date, second_start)
