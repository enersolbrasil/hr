# Copyright 2021 Creu Blanca
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase


class TestHRPersonalEquipment(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.company = cls.env.ref("base.main_company")
        cls.ressuply_loc = cls.env["stock.location"].create(
            {
                "name": "Warehouse Test",
                "location_id": cls.warehouse.view_location_id.id,
            }
        )
        cls.location_employee = cls.env["stock.location"].create(
            {
                "name": "Employee Personal Equipment Virtual Location",
                "location_id": cls.warehouse.view_location_id.id,
                "usage": "transit",
                "is_personal_equipment_location": True,
            }
        )
        cls.route = cls.env["stock.route"].create(
            {
                "name": "Employee Personal Equipment Route",
                "product_categ_selectable": False,
                "product_selectable": True,
                "company_id": cls.company.id,
                "sequence": 10,
            }
        )
        cls.env["stock.rule"].create(
            {
                "name": "Employee Personal Equipment Rule",
                "route_id": cls.route.id,
                "location_src_id": cls.ressuply_loc.id,
                "location_dest_id": cls.location_employee.id,
                "action": "pull",
                "picking_type_id": cls.warehouse.int_type_id.id,
                "procure_method": "make_to_stock",
                "warehouse_id": cls.warehouse.id,
                "company_id": cls.company.id,
                "propagate_cancel": False,
            }
        )
        cls.user = (
            cls.env["res.users"]
            .sudo()
            .create(
                {
                    "name": "Test User",
                    "login": "user@test.com",
                    "email": "user@test.com",
                    "group_ids": [
                        (4, cls.env.ref("base.group_user").id),
                        (4, cls.env.ref("hr.group_hr_user").id),
                        (4, cls.env.ref("stock.group_stock_manager").id),
                    ],
                }
            )
        )
        cls.employee = cls.env["hr.employee"].create(
            {"name": "Employee Test", "user_id": cls.user.id}
        )
        cls.product_personal_equipment_1 = cls.env["product.template"].create(
            {
                "name": "Product Test Personal Equipment",
                "is_personal_equipment": True,
                "route_ids": [(6, 0, cls.route.ids)],
                "type": "consu",
                "uom_id": cls.env.ref("uom.product_uom_unit").id,
            }
        )
        cls.product_personal_equipment_2 = cls.env["product.template"].create(
            {
                "name": "Service Test Personal Equipment 2",
                "is_personal_equipment": True,
                "type": "service",
                "uom_id": cls.env.ref("uom.product_uom_unit").id,
            }
        )
        lines = [
            {
                "name": "Personal Equipment 1",
                "product_id": cls.product_personal_equipment_1.product_variant_id.id,
                "quantity": 3,
                "product_uom_id": cls.env.ref("uom.product_uom_unit").id,
            },
            {
                "name": "Personal Equipment 2",
                "product_id": cls.product_personal_equipment_2.product_variant_id.id,
                "quantity": 2,
                "product_uom_id": cls.env.ref("uom.product_uom_unit").id,
            },
        ]

        cls.personal_equipment_request = (
            cls.env["hr.personal.equipment.request"]
            .with_user(cls.user.id)
            .create(
                {
                    "name": "Personal Equipment Request Test",
                    "line_ids": [(0, 0, line) for line in lines],
                    "location_id": cls.location_employee.id,
                }
            )
        )

    # hr.personal.equipment.request

    def test_get_procurement_group_without_group_set(self):
        self.assertEqual(self.personal_equipment_request.state, "draft")
        self.assertFalse(self.personal_equipment_request.procurement_group_id)
        self.assertFalse(
            self.personal_equipment_request.line_ids[0].procurement_group_id
        )
        self.personal_equipment_request.accept_request()
        self.assertEqual(self.personal_equipment_request.state, "accepted")
        self.assertTrue(self.personal_equipment_request.procurement_group_id)
        self.assertTrue(
            self.personal_equipment_request.line_ids[0].procurement_group_id
        )

    def test_get_procurement_group_with_group_set(self):
        self.assertEqual(self.personal_equipment_request.state, "draft")
        procurement_group_id = self.env["stock.reference"].create(
            {"name": "Existing reference"}
        )
        self.personal_equipment_request.procurement_group_id = procurement_group_id.id
        self.assertTrue(self.personal_equipment_request.procurement_group_id)
        self.assertTrue(
            self.personal_equipment_request.line_ids[0].procurement_group_id
        )
        self.personal_equipment_request.accept_request()
        self.assertEqual(self.personal_equipment_request.state, "accepted")
        self.assertTrue(self.personal_equipment_request.procurement_group_id)
        self.assertTrue(
            self.personal_equipment_request.line_ids[0].procurement_group_id
        )
        self.assertEqual(
            self.personal_equipment_request.procurement_group_id.id,
            procurement_group_id.id,
        )
        self.assertEqual(
            self.personal_equipment_request.line_ids[0].move_ids.reference_ids,
            procurement_group_id,
        )

    def test_compute_picking_count(self):
        self.assertEqual(self.personal_equipment_request.picking_count, 0)
        self.personal_equipment_request.accept_request()
        self.assertEqual(self.personal_equipment_request.picking_count, 1)
        picking = self.personal_equipment_request.picking_ids
        self.assertEqual(
            picking.reference_ids, self.personal_equipment_request.procurement_group_id
        )

    # hr.personal.equipment

    def test_skip_procurement(self):
        self.personal_equipment_request.line_ids[0]._compute_skip_procurement()
        self.assertFalse(self.personal_equipment_request.line_ids[0].skip_procurement)
        self.personal_equipment_request.line_ids[1]._compute_skip_procurement()
        self.assertTrue(self.personal_equipment_request.line_ids[1].skip_procurement)

    def test_compute_qty_delivered(self):
        self.personal_equipment_request.accept_request()
        allocation = self.personal_equipment_request.line_ids[0]
        move = allocation.move_ids[0]
        move.quantity = allocation.quantity
        move.picked = True
        picking = self.personal_equipment_request.picking_ids[0]
        picking._action_done()
        self.assertEqual(allocation.qty_delivered, allocation.quantity)
        self.assertEqual(allocation.state, "valid")

    def _deliver(self, allocation, lots=None):
        """Deliver the whole allocation and return its transfer."""
        move = allocation.move_ids.filtered(lambda m: m.state not in ("done", "cancel"))
        if lots:
            move.lot_ids = lots
        move.quantity = allocation.quantity
        move.picked = True
        move.picking_id._action_done()
        return move.picking_id

    def _return(self, picking, quantity, exchange=False):
        """Return ``quantity`` units of the picking and return the new transfer."""
        wizard = (
            self.env["stock.return.picking"]
            .with_context(active_id=picking.id, active_model="stock.picking")
            .create({"picking_id": picking.id})
        )
        wizard.product_return_moves.quantity = quantity
        action = (
            wizard.action_create_exchanges()
            if exchange
            else wizard.action_create_returns()
        )
        picking = self.env["stock.picking"].browse(action["res_id"])
        picking.move_ids.quantity = quantity
        picking.move_ids.picked = True
        picking._action_done()
        return picking

    def test_qty_delivered_return(self):
        self.personal_equipment_request.accept_request()
        allocation = self.personal_equipment_request.line_ids[0]
        picking = self._deliver(allocation)
        self.assertEqual(allocation.qty_delivered, 3)
        return_picking = self._return(picking, 1)
        self.assertEqual(allocation.qty_delivered, 2)
        # the return of a return delivers the equipment again
        self._return(return_picking, 1)
        self.assertEqual(allocation.qty_delivered, 3)

    def test_qty_delivered_exchange(self):
        # the exchange is procured in the destination of the delivery
        self.route.rule_ids.location_dest_from_rule = True
        self.personal_equipment_request.accept_request()
        allocation = self.personal_equipment_request.line_ids[0]
        picking = self._deliver(allocation)
        self._return(picking, 3, exchange=True)
        self.assertEqual(allocation.qty_delivered, 0)
        self._deliver(allocation)
        self.assertEqual(allocation.qty_delivered, 3)

    def test_qty_delivered_same_product_twice(self):
        request = self.personal_equipment_request
        product = self.product_personal_equipment_1.product_variant_id
        request.line_ids[1].write({"product_id": product.id, "quantity": 2})
        request.accept_request()
        for allocation in request.line_ids:
            allocation.move_ids.quantity = allocation.quantity
            allocation.move_ids.picked = True
        request.picking_ids._action_done()
        self.assertEqual(request.line_ids.mapped("qty_delivered"), [3, 2])

    def test_lot_ids(self):
        product = self.product_personal_equipment_1.product_variant_id
        product.write({"is_storable": True, "tracking": "serial"})
        lots = self.env["stock.lot"].create(
            [{"name": f"PPE-{number}", "product_id": product.id} for number in range(3)]
        )
        self.personal_equipment_request.accept_request()
        allocation = self.personal_equipment_request.line_ids[0]
        self.assertFalse(allocation.lot_ids)
        picking = self._deliver(allocation, lots)
        self.assertEqual(allocation.lot_ids, lots)
        self._return(picking, 3)
        self.assertFalse(allocation.lot_ids)

    def test_officer_accept_request(self):
        """The officer needs neither HR nor inventory rights."""
        self.user.group_ids = [
            Command.set(
                [
                    self.env.ref("base.group_user").id,
                    self.env.ref(
                        "hr_personal_equipment_request.personal_equipment_group_officer"
                    ).id,
                ]
            )
        ]
        self.personal_equipment_request.accept_request()
        self.assertEqual(self.personal_equipment_request.state, "accepted")
        self.assertEqual(len(self.personal_equipment_request.sudo().picking_ids), 1)

    def test_quantity_delivered_skip_procurement(self):
        allocation = self.personal_equipment_request.line_ids[1]
        self.personal_equipment_request.accept_request()
        allocation.validate_allocation()
        self.assertEqual(allocation.qty_delivered, allocation.quantity)

    def test_action_launch_procurement_rule_raise_error(self):
        allocation = self.personal_equipment_request.line_ids[0]
        allocation.location_id = None
        with self.assertRaises(UserError):
            self.personal_equipment_request.accept_request()

    # stock.move

    def test_action_cancel_with_qty_delivered(self):
        allocation = self.personal_equipment_request.line_ids[0]
        self.personal_equipment_request.accept_request()
        self.assertEqual(allocation.state, "accepted")
        picking = self.personal_equipment_request.picking_ids[0]
        picking.action_cancel()
        self.assertEqual(allocation.qty_delivered, 0)
        self.assertEqual(allocation.state, "cancelled")

    def test_action_cancel_without_qty_delivered(self):
        allocation = self.personal_equipment_request.line_ids[0]
        self.personal_equipment_request.accept_request()
        self.assertEqual(allocation.state, "accepted")
        move = allocation.move_ids[0]
        move.quantity = allocation.quantity - 1
        move.picked = True
        picking = self.personal_equipment_request.picking_ids[0]
        picking._action_done()
        back_order = self.personal_equipment_request.picking_ids - picking
        back_order.action_cancel()
        self.assertEqual(allocation.qty_delivered, allocation.quantity - 1)
        self.assertEqual(allocation.state, "valid")

    # direct transfers

    def _set_direct_transfers(self, auto_validate=False):
        picking_type = self.warehouse.int_type_id
        picking_type.default_location_src_id = self.ressuply_loc
        self.company.write(
            {
                "personal_equipment_picking_type_id": picking_type.id,
                "personal_equipment_auto_validate": auto_validate,
            }
        )
        return picking_type

    def test_direct_transfer(self):
        picking_type = self._set_direct_transfers()
        self.personal_equipment_request.accept_request()
        picking = self.personal_equipment_request.picking_ids
        self.assertEqual(len(picking), 1)
        self.assertEqual(picking.picking_type_id, picking_type)
        self.assertEqual(picking.location_id, self.ressuply_loc)
        self.assertEqual(picking.location_dest_id, self.location_employee)
        allocation = self.personal_equipment_request.line_ids[0]
        self.assertEqual(picking.move_ids.personal_equipment_id, allocation)
        self.assertEqual(picking.move_ids.product_uom_qty, allocation.quantity)
        self.assertNotEqual(picking.state, "done")
        self.assertEqual(allocation.state, "accepted")

    def test_direct_transfer_auto_validate(self):
        self._set_direct_transfers(auto_validate=True)
        self.personal_equipment_request.accept_request()
        picking = self.personal_equipment_request.picking_ids
        self.assertEqual(picking.state, "done")
        allocation = self.personal_equipment_request.line_ids[0]
        self.assertEqual(allocation.qty_delivered, allocation.quantity)
        self.assertEqual(allocation.state, "valid")

    def test_direct_transfer_auto_validate_unreserved(self):
        self._set_direct_transfers(auto_validate=True)
        # a storable product without stock cannot be reserved
        self.product_personal_equipment_1.is_storable = True
        self.personal_equipment_request.accept_request()
        picking = self.personal_equipment_request.picking_ids
        self.assertNotEqual(picking.state, "done")
        self.assertEqual(self.personal_equipment_request.line_ids[0].state, "accepted")

    def test_direct_transfer_exchange(self):
        self._set_direct_transfers(auto_validate=True)
        # the direct transfers need no route on the product
        self.product_personal_equipment_1.route_ids = [Command.clear()]
        self.personal_equipment_request.accept_request()
        allocation = self.personal_equipment_request.line_ids[0]
        picking = self.personal_equipment_request.picking_ids
        self._return(picking, 2, exchange=True)
        self.assertEqual(allocation.qty_delivered, 1)
        exchange = allocation.move_ids.filtered(lambda m: m.state != "done")
        self.assertEqual(exchange.product_uom_qty, 2)
        self.assertEqual(exchange.location_id, self.ressuply_loc)
        self.assertEqual(exchange.location_dest_id, self.location_employee)
        exchange.quantity = 2
        exchange.picked = True
        exchange.picking_id._action_done()
        self.assertEqual(allocation.qty_delivered, 3)
        self.assertEqual(allocation.state, "valid")

    def test_full_return_expires_allocation(self):
        self.personal_equipment_request.accept_request()
        allocation = self.personal_equipment_request.line_ids[0]
        picking = self._deliver(allocation)
        self._return(picking, 1)
        self.assertEqual(allocation.state, "valid")
        self._return(picking, 2)
        self.assertEqual(allocation.qty_delivered, 0)
        self.assertEqual(allocation.state, "expired")

    def test_return_of_full_return(self):
        self.personal_equipment_request.accept_request()
        allocation = self.personal_equipment_request.line_ids[0]
        return_picking = self._return(self._deliver(allocation), 3)
        self.assertEqual(allocation.state, "expired")
        self._return(return_picking, 3)
        self.assertEqual(allocation.qty_delivered, 3)
        self.assertEqual(allocation.state, "valid")

    def test_full_exchange_keeps_allocation(self):
        self._set_direct_transfers()
        self.personal_equipment_request.accept_request()
        allocation = self.personal_equipment_request.line_ids[0]
        self._return(self._deliver(allocation), 3, exchange=True)
        self.assertEqual(allocation.qty_delivered, 0)
        self.assertEqual(allocation.state, "valid")
        allocation.move_ids.filtered(lambda m: m.state != "done")._action_cancel()
        self.assertEqual(allocation.state, "expired")

    def _scrap(self, picking, product, quantity, location, lot=None):
        scrap = self.env["stock.scrap"].create(
            {
                "product_id": product.id,
                "scrap_qty": quantity,
                "location_id": location.id,
                "picking_id": picking.id,
                "lot_id": lot and lot.id,
            }
        )
        scrap.do_scrap()
        return scrap

    def test_scrap(self):
        # deliver in the location of the request
        self.route.rule_ids.location_dest_from_rule = True
        self.personal_equipment_request.accept_request()
        allocation = self.personal_equipment_request.line_ids[0]
        picking = self._deliver(allocation)
        product = allocation.product_id
        # scrapped from the warehouse, not from the employee
        self._scrap(picking, product, 1, self.ressuply_loc)
        self.assertEqual(allocation.qty_delivered, 3)
        self._scrap(picking, product, 1, self.location_employee)
        self.assertEqual(allocation.qty_delivered, 2)
        self.assertEqual(allocation.state, "valid")
        self._scrap(picking, product, 2, self.location_employee)
        self.assertEqual(allocation.qty_delivered, 0)
        self.assertEqual(allocation.state, "expired")

    def test_scrap_lot(self):
        # deliver in the location of the request
        self.route.rule_ids.location_dest_from_rule = True
        product = self.product_personal_equipment_1.product_variant_id
        product.write({"is_storable": True, "tracking": "serial"})
        lots = self.env["stock.lot"].create(
            [{"name": f"PPE-{number}", "product_id": product.id} for number in range(3)]
        )
        self.personal_equipment_request.accept_request()
        allocation = self.personal_equipment_request.line_ids[0]
        picking = self._deliver(allocation, lots)
        self._scrap(picking, product, 1, self.location_employee, lots[0])
        self.assertEqual(allocation.lot_ids, lots[1:])
        self.assertEqual(allocation.qty_delivered, 2)

    def test_action_view_pickings(self):
        action = self.personal_equipment_request.action_view_pickings()
        self.assertEqual(action["name"], "Transfers")
