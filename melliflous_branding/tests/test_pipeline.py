# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from datetime import date
from pathlib import Path

from melliflous_branding.card_access import match_request
from melliflous_branding.pipeline import (
	DISPATCH_FIELD_DEFS,
	GOODS_READY_FIELD,
	ORDER_TRACK_FIELDS,
	PAYMENT_COLOURS,
	STAGES,
	WATCHED_DOCTYPES,
	apply_dispatch_cleaning,
	apply_known_profiles,
	board_customers,
	build_pipeline,
	column_list,
	clean_dispatch_details,
	delivery_note_draft,
	build_invoice_payment_details,
	derive_order,
	eway_defaults,
	dispatch_caption,
	dispatch_sources,
	documents_for_order,
	next_stage,
	order_timeline,
	payment_exit_error,
	persists_before_dialog,
	primary_from_documents,
	stage_transition,
	validate_stage_move,
	progress_tone,
	secondary_figures,
	target_progress,
)

PACKAGE = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 1)
MONTH = (date(2026, 12, 1), date(2026, 12, 31))


def order(**kwargs):
	base = {"docstatus": 1, "customer": "AJ Traders", "amount": 1000}
	base.update(kwargs)
	return base


class PipelineStageTests(unittest.TestCase):
	def test_stages_follow_the_documents(self):
		quote = derive_order(order(kind="quotation", name="QTN-1", date="2026-11-28", docstatus=0, status="Open"), TODAY)
		self.assertEqual(quote["stage"], "quotation")
		self.assertEqual(quote["colour"], "slate")
		self.assertEqual(quote["hex"], "#64748b")
		self.assertFalse(quote["stuck"])

		waiting = derive_order(order(kind="sales_order", name="SO-OLD", date="2026-11-27", status="To Deliver and Bill"), TODAY)
		self.assertEqual(waiting["stage"], "sales_order")
		self.assertEqual(waiting["colour"], "blue")
		self.assertTrue(waiting["stuck"])
		self.assertIn("not invoiced", waiting["stuck_reason"])

		fresh = derive_order(order(kind="sales_order", name="SO-NEW", date="2026-11-30", status="To Bill"), TODAY)
		self.assertEqual(fresh["stage"], "sales_order")
		self.assertFalse(fresh["stuck"])

		invoiced = derive_order(
			order(
				kind="sales_order",
				name="SO-BILL",
				date="2026-11-20",
				status="To Deliver",
				billed=1,
				invoice_name="SI-1",
				invoice_date="2026-11-28",
				invoice_amount=1000,
				outstanding=1000,
				due_date="2026-12-10",
			),
			TODAY,
		)
		self.assertEqual(invoiced["stage"], "invoiced")
		self.assertEqual(invoiced["colour"], "indigo")
		self.assertEqual(invoiced["hex"], "#4f46e5")
		self.assertFalse(invoiced["stuck"])
		lingering = derive_order(
			order(
				kind="sales_order",
				name="SO-LINGER",
				date="2026-11-01",
				status="To Deliver",
				billed=1,
				invoice_name="SI-LINGER",
				invoice_date="2026-11-01",
				invoice_amount=1000,
				outstanding=1000,
				due_date="2026-12-20",
			),
			TODAY,
		)
		self.assertEqual(lingering["stage"], "invoiced")
		self.assertTrue(lingering["stuck"])

		ready = derive_order(
			order(
				kind="sales_order",
				name="SO-READY",
				date="2026-11-30",
				billed=1,
				invoice_date="2026-11-30",
				invoice_amount=800,
				outstanding=800,
				due_date="2026-12-15",
				goods_ready=1,
				goods_ready_on="2026-11-30",
			),
			TODAY,
		)
		self.assertEqual(ready["stage"], "invoiced")
		self.assertEqual(ready["colour"], "indigo")
		self.assertFalse(ready["stuck"])

		left = derive_order(
			order(
				kind="sales_order",
				name="SO-OUT",
				date="2026-11-20",
				billed=1,
				invoice_date="2026-11-25",
				invoice_amount=1000,
				outstanding=1000,
				paid=0,
				due_date="2026-12-20",
				dispatched=1,
				dn_docstatus=1,
				dn_name="DN-1",
				dispatch_date="2026-12-01",
				vehicle="mh01ab1234",
			),
			TODAY,
		)
		self.assertEqual(left["stage"], "dispatched")
		self.assertEqual(left["colour"], "teal")
		self.assertEqual(left["dispatch_text"], "Dispatched on 01-12-2026, MH01AB1234")
		self.assertFalse(left["stuck"])

		part = derive_order(
			order(
				kind="sales_order",
				name="SO-PART",
				date="2026-11-20",
				billed=1,
				invoice_date="2026-11-25",
				invoice_amount=1000,
				outstanding=400,
				paid=600,
				due_date="2026-12-20",
				dispatched=1,
				dn_docstatus=1,
				dispatch_date="2026-11-28",
				vehicle="BR01C9",
			),
			TODAY,
		)
		self.assertEqual(part["stage"], "payment")
		self.assertEqual(part["payment_status"], "part_paid")
		self.assertEqual(part["colour"], "light-green")
		self.assertEqual(part["hex"], PAYMENT_COLOURS["part_paid"]["hex"])

		late = derive_order(
			order(
				kind="invoice",
				name="SI-LATE",
				date="2026-11-01",
				invoice_date="2026-11-01",
				invoice_amount=500,
				outstanding=500,
				paid=0,
				due_date="2026-11-20",
				dispatched=1,
				dn_docstatus=1,
				dispatch_date="2026-11-02",
			),
			TODAY,
		)
		self.assertEqual(late["payment_status"], "overdue")
		self.assertEqual(late["hex"], "#dc2626")
		self.assertTrue(late["stuck"])
		self.assertIn("overdue", late["stuck_reason"].casefold())

		paid = derive_order(
			order(
				kind="sales_order",
				name="SO-PAID",
				date="2026-12-01",
				billed=1,
				invoice_date="2026-12-01",
				outstanding=0,
				dispatched=1,
				dn_docstatus=1,
				dispatch_date="2026-12-01",
			),
			TODAY,
		)
		self.assertEqual(paid["payment_status"], "paid")
		self.assertTrue(paid["complete"])

	def test_closed_and_draft_documents_are_not_a_stage(self):
		self.assertIsNone(derive_order(order(kind="quotation", name="QTN-L", date="2026-12-01", status="Ordered"), TODAY))
		self.assertIsNone(derive_order(order(kind="quotation", name="QTN-X", date="2026-12-01", status="Lost", docstatus=1), TODAY))
		self.assertIsNone(derive_order(order(kind="sales_order", name="SO-D", date="2026-12-01", docstatus=0, status="Draft"), TODAY))
		self.assertIsNone(derive_order(order(kind="sales_order", name="SO-C", date="2026-12-01", docstatus=2, status="Cancelled"), TODAY))
		draft_note = derive_order(
			order(
				kind="sales_order",
				name="SO-PACK",
				date="2026-12-01",
				billed=1,
				invoice_date="2026-12-01",
				outstanding=1000,
				goods_ready=1,
				dispatched=1,
				dn_docstatus=0,
			),
			TODAY,
		)
		self.assertEqual(draft_note["stage"], "invoiced")

	def test_the_board_puts_a_distributor_on_the_latest_open_order(self):
		board = build_pipeline(
			[
				{
					"customer": "AJ Traders",
					"customer_name": "AJ Traders",
					"territory": "Patna",
					"company": "Foods",
					"primary_achieved": 4500,
					"primary_target": 10000,
					"secondary_achieved": 9000,
					"secondary_target": 10000,
					"orders": [
						order(kind="sales_order", name="SO-1", date="2026-11-20", billed=1, invoice_date="2026-11-28", outstanding=1000, due_date="2026-12-20"),
						order(kind="quotation", name="QTN-9", date="2026-12-01", docstatus=0, status="Draft", amount=2500),
					],
				}
			],
			TODAY,
			*MONTH,
		)
		columns = {row["key"]: row for row in board["stages"]}
		self.assertEqual([row["key"] for row in board["stages"]], [row["key"] for row in STAGES])
		self.assertEqual(columns["quotation"]["count"], 1)
		self.assertEqual(columns["quotation"]["total"], 2500)
		self.assertEqual(columns["invoiced"]["count"], 1)
		self.assertEqual(columns["invoiced"]["total"], 1000)
		card = columns["quotation"]["cards"][0]
		self.assertEqual(card["order_no"], "QTN-9")
		self.assertEqual(card["documents"][0]["name"], "QTN-9")
		self.assertEqual(columns["invoiced"]["cards"][0]["documents"][0]["name"], "SO-1")
		self.assertEqual(card["primary"]["tone"], "red")
		self.assertEqual(card["primary"]["pct"], 45.0)
		self.assertEqual(card["secondary"]["tone"], "green")
		self.assertEqual(card["secondary"]["pct"], 90.0)

		only_paid = build_pipeline(
			[
				{
					"customer": "Old",
					"customer_name": "Old",
					"orders": [
						order(
							kind="sales_order",
							name="SO-DONE",
							date="2026-11-02",
							billed=1,
							invoice_date="2026-11-02",
							outstanding=0,
							dispatched=1,
							dn_docstatus=1,
							dispatch_date="2026-11-03",
						)
					],
				}
			],
			TODAY,
			*MONTH,
		)
		quiet = {row["key"]: row for row in only_paid["stages"]}
		self.assertEqual(quiet["none"]["count"], 1)
		self.assertEqual(quiet["none"]["cards"][0]["customer"], "Old")
		self.assertEqual(only_paid["profile_count"], 1)
		both = build_pipeline(
			[
				{"customer": "Quiet", "customer_name": "Quiet Stores", "orders": []},
				{
					"customer": "Busy",
					"customer_name": "Busy Traders",
					"orders": [order(kind="sales_order", name="SO-BUSY", date="2026-12-02", status="To Bill")],
				},
			],
			TODAY,
			*MONTH,
		)
		both_columns = {row["key"]: row for row in both["stages"]}
		self.assertEqual(both["profile_count"], 2)
		self.assertEqual(both_columns["none"]["count"], 1)
		self.assertEqual(both_columns["sales_order"]["count"], 1)

		filtered = build_pipeline(
			[
				{
					"customer": "AJ Traders",
					"customer_name": "AJ Traders",
					"primary_achieved": 9500,
					"primary_target": 10000,
					"orders": [order(kind="sales_order", name="SO-1", date="2026-12-01", status="To Bill")],
				}
			],
			TODAY,
			*MONTH,
			stage="Invoiced",
		)
		self.assertEqual(sum(column["count"] for column in filtered["stages"]), 0)
		shown = build_pipeline(
			[
				{
					"customer": "AJ Traders",
					"customer_name": "AJ Traders",
					"primary_achieved": 9500,
					"primary_target": 10000,
					"orders": [order(kind="sales_order", name="SO-1", date="2026-12-01", status="To Bill")],
				}
			],
			TODAY,
			*MONTH,
			stage="Sales Order",
		)
		shown_columns = {row["key"]: row for row in shown["stages"]}
		self.assertEqual(shown_columns["sales_order"]["cards"][0]["primary"]["tone"], "green")

	def test_targets_and_secondary_sales(self):
		self.assertEqual(progress_tone(49.9), "red")
		self.assertEqual(progress_tone(50), "amber")
		self.assertEqual(progress_tone(89.9), "amber")
		self.assertEqual(progress_tone(90), "green")
		self.assertIsNone(target_progress(100, None)["pct"])
		self.assertEqual(target_progress(100, None)["tone"], "neutral")
		missing = secondary_figures([], [], [], 30)
		self.assertIsNone(missing["target"])
		counted = secondary_figures(
			[{"date": "2026-12-02", "entry_mode": "Enter items", "docstatus": 1, "qty": 2, "rate": 10, "amount": 20}],
			[{"docstatus": 1, "target": 100, "sales": 20, "entry_mode": "Enter items"}],
			[50],
			30,
		)
		self.assertEqual(counted["achieved"], 20)
		self.assertEqual(counted["target"], 100)
		self.assertEqual(counted["tone"], "red")
		daily = secondary_figures([], [{"docstatus": 1, "sales": 80, "target": 0, "entry_mode": "Amount only"}], [10], 30)
		self.assertEqual(daily["achieved"], 80)
		self.assertEqual(daily["target"], 300)

	def test_dispatch_draft_never_submits(self):
		self.assertEqual(dispatch_caption("2026-12-01", "MH01AB1234"), "Dispatched on 01-12-2026, MH01AB1234")
		cleaned = clean_dispatch_details(
			{"vehicle_no": " mh01ab1234 ", "driver_phone": "+91 98765-43210", "no_of_boxes": "4", "docstatus": 1}
		)
		self.assertEqual(cleaned["custom_vehicle_no"], "MH01AB1234")
		self.assertEqual(cleaned["custom_driver_phone"], "+919876543210")
		self.assertEqual(cleaned["custom_no_of_boxes"], 4)
		self.assertNotIn("docstatus", cleaned)
		draft = delivery_note_draft(
			{
				"doctype": "Sales Order",
				"name": "SO-1",
				"customer": "AJ Traders",
				"company": "Foods",
				"items": [{"item_code": "Chilli", "qty": 2, "rate": 10, "name": "SOI-1"}],
			},
			{"vehicle_no": "br1", "docstatus": 1},
			TODAY,
		)
		self.assertEqual(draft["docstatus"], 0)
		self.assertEqual(draft["doctype"], "Delivery Note")
		self.assertEqual(draft["items"][0]["against_sales_order"], "SO-1")
		self.assertEqual(draft["items"][0]["so_detail"], "SOI-1")
		self.assertEqual(apply_dispatch_cleaning({"doctype": "Sales Order", "custom_vehicle_no": "ab"}), {})
		names = {row["fieldname"] for row in DISPATCH_FIELD_DEFS}
		for field in (
			"custom_dispatch_date",
			"custom_dispatch_time",
			"custom_vehicle_no",
			"custom_transporter",
			"custom_driver_name",
			"custom_driver_phone",
			"custom_lr_no",
			"custom_eway_bill_no",
			"custom_no_of_boxes",
			"custom_weight",
			"custom_loaded_vehicle_photo",
			"custom_dispatch_remarks",
			"custom_goods_ready",
		):
			self.assertIn(field, names)
		self.assertEqual(GOODS_READY_FIELD["fieldname"], "custom_goods_ready")
		self.assertEqual(GOODS_READY_FIELD["fieldtype"], "Check")

	def test_timeline_and_dispatch_sources(self):
		raw = order(
			kind="sales_order",
			name="SO-1",
			date="2026-12-01",
			billed=1,
			invoice_name="SI-1",
			invoice_date="2026-12-01",
			outstanding=1000,
			dispatched=1,
			dn_docstatus=1,
			dn_name="DN-1",
			dispatch_date="2026-12-01",
			vehicle="MH01",
		)
		events = order_timeline([raw], TODAY)
		texts = [row["text"] for row in events]
		self.assertIn("Dispatched on 01-12-2026, MH01", texts)
		self.assertTrue(any(row["colour"] == "teal" for row in events))
		self.assertEqual(dispatch_sources([raw], TODAY), [])
		open_order = order(kind="sales_order", name="SO-2", date="2026-12-01", status="To Bill")
		sources = dispatch_sources([open_order], TODAY)
		self.assertEqual(sources[0]["doctype"], "Sales Order")
		self.assertEqual(sources[0]["name"], "SO-2")

	def test_column_header_filters_match_the_cards(self):
		today = date(2026, 12, 10)
		board = build_pipeline(
			[
				{
					"customer": "Raushan Jee",
					"customer_name": "Raushan Jee",
					"orders": [
						order(
							kind="quotation",
							name="SKG-QTN-2611-006",
							customer="Raushan Jee",
							date="2026-11-21",
							docstatus=0,
							status="Draft",
							amount=15250,
						)
					],
				},
				{
					"customer": "Order Shop",
					"customer_name": "Order Shop",
					"orders": [
						order(kind="quotation", name="QTN-OLDER", customer="Order Shop", date="2026-11-01", docstatus=0, status="Open", amount=100),
						order(kind="sales_order", name="SO-NOV", customer="Order Shop", date="2026-11-15", status="To Deliver and Bill", amount=4000),
					],
				},
				{
					"customer": "Bill Shop",
					"customer_name": "Bill Shop",
					"orders": [
						order(
							kind="invoice",
							name="SI-NOV",
							customer="Bill Shop",
							date="2026-11-20",
							invoice_name="SI-NOV",
							invoice_date="2026-11-20",
							outstanding=500,
							due_date="2026-12-20",
							amount=500,
						)
					],
				},
				{
					"customer": "Pack Shop",
					"customer_name": "Pack Shop",
					"orders": [
						order(
							kind="sales_order",
							name="SO-PACK",
							customer="Pack Shop",
							date="2026-11-18",
							billed=0,
							outstanding=800,
							goods_ready=1,
							goods_ready_on="2026-11-19",
							amount=800,
						)
					],
				},
				{
					"customer": "Ship Shop",
					"customer_name": "Ship Shop",
					"orders": [
						order(
							kind="sales_order",
							name="SO-SHIP",
							customer="Ship Shop",
							date="2026-11-10",
							billed=1,
							invoice_name="SI-SHIP",
							invoice_date="2026-11-12",
							outstanding=800,
							due_date="2026-12-25",
							dispatched=1,
							dn_docstatus=1,
							dn_name="DN-NOV",
							dispatch_date="2026-11-18",
							amount=900,
						)
					],
				},
				{
					"customer": "Late Shop",
					"customer_name": "Late Shop",
					"orders": [
						order(
							kind="invoice",
							name="SI-LATE",
							customer="Late Shop",
							date="2026-11-01",
							invoice_name="SI-LATE",
							invoice_date="2026-11-01",
							outstanding=500,
							due_date="2026-11-20",
							dispatched=1,
							dn_docstatus=1,
							dn_name="DN-LATE",
							dispatch_date="2026-11-02",
							amount=500,
						)
					],
				},
				{"customer": "Quiet Co", "customer_name": "Quiet Co", "orders": []},
				{
					"customer": "Done Co",
					"customer_name": "Done Co",
					"orders": [
						order(
							kind="sales_order",
							name="SO-DONE",
							customer="Done Co",
							date="2026-11-02",
							billed=1,
							invoice_name="SI-DONE",
							invoice_date="2026-11-02",
							outstanding=0,
							dispatched=1,
							dn_docstatus=1,
							dn_name="DN-DONE",
							dispatch_date="2026-11-03",
							amount=100,
						)
					],
				},
			],
			today,
			date(2026, 12, 1),
			date(2026, 12, 31),
		)
		columns = {row["key"]: row for row in board["stages"]}
		self.assertEqual(self._listed(columns["quotation"]), ("Quotation", ["QTN-OLDER", "SKG-QTN-2611-006"]))
		self.assertEqual(self._listed(columns["sales_order"]), ("Sales Order", ["SO-NOV"]))
		self.assertEqual(self._listed(columns["invoiced"]), ("Sales Invoice", ["SI-NOV"]))
		self.assertEqual(self._listed(columns["goods_ready"]), ("Sales Order", ["SO-PACK"]))
		self.assertEqual(self._listed(columns["dispatched"]), ("Delivery Note", ["DN-NOV"]))
		self.assertEqual(self._listed(columns["payment"]), ("Sales Invoice", ["SI-LATE"]))
		self.assertEqual(columns["none"]["list"]["doctype"], "Customer")
		self.assertEqual(set(self._listed(columns["none"])[1]), {"Quiet Co", "Done Co"})
		self.assertIn("QTN-OLDER", self._listed(columns["quotation"])[1])
		self.assertNotIn("DN-DONE", self._listed(columns["dispatched"])[1])
		self.assertNotIn("SI-DONE", self._listed(columns["payment"])[1])
		for column in board["stages"]:
			self.assertNotIn("Between", str(column["list"]["filters"]))
			self.assertNotIn("transaction_date", column["list"]["filters"])
			self.assertNotIn("posting_date", column["list"]["filters"])
			self.assertEqual(column["count"], len(self._listed(column)[1]))
		page = (PACKAGE / "melliflous_branding" / "page" / "distributor_360" / "distributor_360.js").read_text()
		self.assertIn("column.list", page)
		self.assertNotIn('transaction_date: ["Between", month]', page)
		empty = column_list([], "Quotation")
		self.assertEqual(empty["doctype"], "Quotation")
		self.assertEqual(empty["filters"]["name"], ["in", ["__none__"]])
		quiet = build_pipeline(
			[{"customer": "Only Quiet", "customer_name": "Only Quiet", "orders": []}],
			today,
			date(2026, 12, 1),
			date(2026, 12, 31),
		)
		empty_columns = {row["key"]: row for row in quiet["stages"]}
		self.assertEqual(empty_columns["quotation"]["list"]["doctype"], "Quotation")
		self.assertEqual(empty_columns["quotation"]["list"]["filters"]["name"], ["in", ["__none__"]])
		self.assertEqual(empty_columns["sales_order"]["list"]["doctype"], "Sales Order")
		self.assertEqual(empty_columns["invoiced"]["list"]["doctype"], "Sales Invoice")
		self.assertEqual(empty_columns["dispatched"]["list"]["doctype"], "Delivery Note")
		self.assertEqual(empty_columns["payment"]["list"]["doctype"], "Sales Invoice")
		self.assertEqual(self._listed(empty_columns["none"]), ("Customer", ["Only Quiet"]))

	def _listed(self, column):
		names = column["list"]["filters"]["name"]
		self.assertEqual(names[0], "in")
		return column["list"]["doctype"], [name for name in names[1] if name != "__none__"]

	def test_every_invoice_quotation_and_order_is_counted(self):
		board = build_pipeline(
			[
				{
					"customer": "Anil Traders",
					"customer_name": "Anil Traders",
					"orders": [
						order(kind="quotation", name="QTN-1", customer="Anil Traders", date="2026-12-01", docstatus=0, status="Open", amount=100),
						order(kind="quotation", name="QTN-2", customer="Anil Traders", date="2026-12-02", docstatus=0, status="Draft", amount=200),
						order(kind="sales_order", name="SO-1", customer="Anil Traders", date="2026-12-01", status="To Bill", amount=50),
						order(kind="sales_order", name="SO-2", customer="Anil Traders", date="2026-12-03", status="To Bill", amount=70),
						order(
							kind="sales_order",
							name="SO-BILLED",
							customer="Anil Traders",
							date="2026-12-01",
							status="To Deliver",
							amount=6000,
							per_billed=100,
							invoices=[
								{"name": "SI-1", "date": "2026-12-01", "amount": 1000, "outstanding": 1000, "paid": 0, "due_date": "2026-12-20"},
								{"name": "SI-2", "date": "2026-12-02", "amount": 2000, "outstanding": 0, "paid": 2000},
								{"name": "SI-3", "date": "2026-12-03", "amount": 3000, "outstanding": 3000, "paid": 0, "due_date": "2026-12-28"},
							],
						),
					],
				}
			],
			TODAY,
			*MONTH,
		)
		columns = {row["key"]: row for row in board["stages"]}
		self.assertEqual(columns["quotation"]["count"], 2)
		self.assertEqual(columns["quotation"]["total"], 300)
		self.assertEqual(set(self._listed(columns["quotation"])[1]), {"QTN-1", "QTN-2"})
		self.assertEqual(columns["sales_order"]["count"], 2)
		self.assertEqual(set(self._listed(columns["sales_order"])[1]), {"SO-1", "SO-2"})
		self.assertNotIn("SO-BILLED", self._listed(columns["sales_order"])[1])
		self.assertEqual(columns["invoiced"]["count"], 2)
		self.assertEqual(columns["invoiced"]["total"], 4000)
		self.assertEqual(set(self._listed(columns["invoiced"])[1]), {"SI-1", "SI-3"})
		self.assertEqual(columns["payment"]["count"], 1)
		self.assertEqual(self._listed(columns["payment"]), ("Sales Invoice", ["SI-2"]))
		self.assertFalse(columns["payment"]["cards"][0]["stuck"])
		self.assertEqual(len(documents_for_order(board and order(kind="invoice", name="SI-X", date="2026-12-01"), TODAY)), 1)
		paid = derive_order(
			order(
				kind="invoice",
				name="SI-ANIL",
				date="2026-11-20",
				invoice_name="SI-ANIL",
				invoice_date="2026-11-20",
				outstanding=0,
				paid=4000,
				amount=4000,
			),
			TODAY,
		)
		self.assertEqual(paid["stage"], "payment")
		self.assertEqual(paid["payment_status"], "paid")
		self.assertTrue(paid["complete"])
		self.assertFalse(paid["stuck"])
		self.assertEqual(next_stage("sales_order"), "goods_ready")
		self.assertEqual(next_stage("goods_ready"), "invoiced")
		self.assertEqual(next_stage("invoiced"), "dispatched")
		self.assertEqual(next_stage("payment"), "payment")
		self.assertEqual([row["key"] for row in STAGES if row["key"] != "none"], ["quotation", "sales_order", "goods_ready", "invoiced", "dispatched", "payment"])
		drafted = stage_transition(
			{"doctype": "Quotation", "name": "QTN-1", "stage": "quotation", "customer": "Anil Traders", "company": "Foods"},
			"",
			TODAY,
		)
		self.assertEqual(drafted["target"], "sales_order")
		self.assertEqual(drafted["create"], "Sales Order")
		self.assertEqual(drafted["docstatus"], 0)
		self.assertEqual(drafted["fields"]["custom_pipeline_stage"], "sales_order")
		cleared = stage_transition({"doctype": "Sales Invoice", "name": "SI-1", "stage": "invoiced", "outstanding": 1000}, "clear", TODAY)
		self.assertEqual(cleared["target"], "invoiced")
		self.assertEqual(cleared["create"], "")
		self.assertEqual(cleared["fields"]["custom_pipeline_stage_on"], "2026-12-01")
		advanced = derive_order(
			order(
				kind="invoice",
				name="SI-OLD",
				date="2026-11-01",
				invoice_date="2026-11-01",
				outstanding=800,
				pipeline_stage="goods_ready",
				pipeline_stage_on="2026-12-01",
			),
			TODAY,
		)
		self.assertEqual(advanced["stage"], "goods_ready")
		self.assertFalse(advanced["stuck"])
		records = (PACKAGE / "pipeline_records.py").read_text()
		self.assertIn("def make_pipeline_move", records)
		self.assertIn("stage_transition", records)
		self.assertNotIn(".submit(", records)

	def test_the_card_the_hooks_and_the_colours_are_wired(self):
		self.assertEqual(
			match_request("", "melliflous_branding.pipeline_records.distributor_pipeline"),
			("distributor", "View"),
		)
		self.assertEqual(
			match_request("", "melliflous_branding.pipeline_records.make_dispatch_note"),
			("distributor", "Create & Edit"),
		)
		hooks = (PACKAGE / "hooks.py").read_text()
		records = (PACKAGE / "pipeline_records.py").read_text()
		page = (PACKAGE / "melliflous_branding" / "page" / "distributor_360" / "distributor_360.js").read_text()
		script = (PACKAGE / "public" / "js" / "dispatch.js").read_text()
		for doctype in WATCHED_DOCTYPES:
			self.assertIn(doctype, hooks)
		self.assertIn("pipeline_records.note_pipeline_document", hooks)
		self.assertIn("20261217c", hooks)
		self.assertIn("js/dispatch.js", hooks)
		self.assertNotIn(".submit(", records)
		self.assertIn("docstatus = 0", records)
		self.assertIn("Create & Edit", records)
		self.assertIn("distributor_pipeline", page)
		self.assertIn("make_dispatch_note", page)
		self.assertIn("make_pipeline_move", page)
		self.assertIn("Clear stuck", page)
		self.assertIn("parties-khata", page)
		self.assertIn("Next", page)
		self.assertIn("Order timeline", page)
		self.assertIn("#64748b", page)
		self.assertIn("#2563eb", page)
		self.assertIn("#4f46e5", page)
		self.assertIn("#d97706", page)
		self.assertIn("#0f766e", page)
		self.assertIn("#15803d", page)
		self.assertIn("#dcfce7", page)
		self.assertIn("#dc2626", page)
		self.assertIn(".pipe-fill.tone-red", page)
		self.assertIn(".pipe-fill.tone-amber", page)
		self.assertIn(".pipe-fill.tone-green", page)
		self.assertIn("All territories", page)
		self.assertIn("All stages", page)
		self.assertIn('@media (max-width: 720px)', page)
		self.assertIn("melliflous_access", script)
		self.assertIn("Create draft", script)
		self.assertNotIn(".submit(", script)
		self.assertIn("v0_27.ensure_dispatch", (PACKAGE / "patches.txt").read_text())

	def test_customers_without_a_profile_still_show_their_bills(self):
		profiles = [
			{
				"customer": "Anil Traders - 1",
				"customer_name": "Anil Traders - 1",
				"territory": "Motihari",
				"owner": "Administrator",
				"has_profile": True,
			}
		]
		selling = [
			_bill("Sales Invoice", "SI/2026/27/335", "Anil Traders - 1", 1000),
			_bill("Sales Invoice", "SI/2026/27/337", "Shree Radha Supplier", 2000),
			_bill("Quotation", "SKG-QTN-2612-004", "Shree Radha Supplier", 400, docstatus=0),
			_bill("Sales Invoice", "SI/2026/27/336", "SHREE BALAJI ENTERPRISES", 3000),
			_bill("Quotation", "SKG-QTN-2612-003", "SHREE BALAJI ENTERPRISES", 500, docstatus=0),
			_bill("Quotation", "SKG-QTN-2612-005", "ATHARV AGENCY", 600, docstatus=0),
			_bill("Sales Order", "SO-ATHARV", "ATHARV AGENCY", 150),
			_bill("Quotation", "SKG-QTN-2612-002", "SUBHARTI JANKALYAN SAMITI", 700, docstatus=0),
			_bill("Sales Invoice", "SI-GONE", "Cancelled Shop", 9999, docstatus=2),
		]
		rows = board_customers(profiles, selling)
		by_name = {row["customer"]: row for row in rows}
		self.assertEqual(
			set(by_name),
			{
				"Anil Traders - 1",
				"Shree Radha Supplier",
				"SHREE BALAJI ENTERPRISES",
				"ATHARV AGENCY",
				"SUBHARTI JANKALYAN SAMITI",
			},
		)
		self.assertTrue(by_name["Anil Traders - 1"]["has_profile"])
		self.assertFalse(by_name["Shree Radha Supplier"]["has_profile"])
		self.assertFalse(by_name["ATHARV AGENCY"]["has_profile"])
		orders = {}
		kinds = {"Sales Invoice": "invoice", "Quotation": "quotation", "Sales Order": "sales_order"}
		for row in selling:
			if int(row["docstatus"]) == 2:
				continue
			kind = kinds[row["doctype"]]
			orders.setdefault(row["customer"], []).append(
				order(
					kind=kind,
					name=row["name"],
					customer=row["customer"],
					date="2026-12-01",
					amount=row["amount"],
					docstatus=row["docstatus"],
					status="Open" if kind == "quotation" else "To Bill",
					outstanding=row["amount"] if kind == "invoice" else 0,
					invoice_name=row["name"] if kind == "invoice" else "",
					invoice_date="2026-12-01" if kind == "invoice" else None,
					invoice_amount=row["amount"] if kind == "invoice" else 0,
					due_date="2026-12-20" if kind == "invoice" else None,
				)
			)
		board = build_pipeline([{**row, "orders": orders.get(row["customer"], [])} for row in rows], TODAY, *MONTH)
		columns = {column["key"]: column for column in board["stages"]}
		self.assertEqual(columns["invoiced"]["count"], 3)
		self.assertEqual(columns["invoiced"]["total"], 6000)
		self.assertEqual(
			set(self._listed(columns["invoiced"])[1]),
			{"SI/2026/27/335", "SI/2026/27/337", "SI/2026/27/336"},
		)
		self.assertEqual(columns["quotation"]["count"], 4)
		self.assertEqual(columns["quotation"]["total"], 2200)
		self.assertEqual(
			set(self._listed(columns["quotation"])[1]),
			{"SKG-QTN-2612-004", "SKG-QTN-2612-003", "SKG-QTN-2612-005", "SKG-QTN-2612-002"},
		)
		self.assertEqual(self._listed(columns["sales_order"]), ("Sales Order", ["SO-ATHARV"]))
		self.assertEqual(columns["sales_order"]["total"], 150)
		shree = [card for card in columns["invoiced"]["cards"] if card["customer"] == "Shree Radha Supplier"][0]
		self.assertFalse(shree["has_profile"])
		anil = [card for card in columns["invoiced"]["cards"] if card["customer"] == "Anil Traders - 1"][0]
		self.assertTrue(anil["has_profile"])
		marked = apply_known_profiles(
			[{"customer": "Anil Traders - 1", "has_profile": False}, {"customer": "Walk In", "has_profile": False}],
			[{"customer": "Anil Traders", "customer_name": "Anil Traders"}],
		)
		self.assertTrue(marked[0]["has_profile"])
		self.assertFalse(marked[1]["has_profile"])
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertIn("distributorControl.set_value(card.customer)", page)
		self.assertIn("Create profile", page)
		self.assertNotIn("openKhata(card.customer)", page.split("function pipelineCard", 1)[1].split("function pipelineDocument", 1)[0])
		records = (PACKAGE / "pipeline_records.py").read_text()
		pipeline = records.split("def distributor_pipeline", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("board_customers", pipeline)
		self.assertIn("_selling_customers", pipeline)
		self.assertIn("_order_facts(customers, company, start, end, today, division)", pipeline)
		self.assertIn("doc.`division`", records)
		self.assertIn("doc.`company`", records)
		selling_sql = records.split("def _selling_customers", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("doc.`{party}`", selling_sql)
		self.assertIn("doc.`docstatus` < 2", selling_sql)
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertIn("No profile", page)
		self.assertIn("division: filters.division", page)
		query = (PACKAGE / "distributor_records.py").read_text().split("def distributor_link_query", 1)[1].split("\ndef _page_int", 1)[0]
		self.assertIn("selling_customer_names", query)


class PaymentStageTests(unittest.TestCase):
	def test_rounded_unpaid_invoice_is_not_part_paid(self):
		row = derive_order(
			order(
				kind="invoice",
				name="SI-ROUND",
				date="2026-12-01",
				invoice_date="2026-12-01",
				grand=1000.4,
				rounded_total=1000,
				amount=1000.4,
				outstanding=1000,
				paid=0.4,
			),
			TODAY,
		)
		self.assertNotEqual(row["payment_status"], "part_paid")
		self.assertEqual(row["collected"], 0)
		self.assertEqual(row["pending"], 1000)
		self.assertFalse(row["settled"])

	def test_collected_and_pending_on_a_part_payment(self):
		row = derive_order(
			order(
				kind="invoice",
				name="SI-PART",
				date="2026-12-01",
				invoice_date="2026-12-01",
				rounded_total=107071,
				amount=107071,
				outstanding=57071,
				paid=50000,
				dispatched=1,
				dn_docstatus=1,
			),
			TODAY,
		)
		self.assertEqual(row["stage"], "payment")
		self.assertEqual(row["collected"], 50000)
		self.assertEqual(row["pending"], 57071)
		self.assertEqual(row["percent"], 47)

	def test_timeline_keeps_one_row_per_invoice(self):
		events = order_timeline(
			[
				order(
					kind="invoice",
					name="SI/337",
					date="2026-12-01",
					invoice_name="SI/337",
					invoice_date="2026-12-01",
					outstanding=1000,
					goods_ready=1,
					amount=1000,
				)
			],
			TODAY,
		)
		names = [row["name"] for row in events if row["name"] == "SI/337"]
		self.assertEqual(len(names), 1)
		self.assertEqual(events[0]["text"], "Invoiced")

	def test_quotations_are_not_primary_achieved(self):
		self.assertEqual(
			primary_from_documents(
				[
					{"doctype": "Quotation", "docstatus": 0, "grand_total": 2500},
					{"doctype": "Quotation", "docstatus": 1, "grand_total": 4000},
					{"doctype": "Sales Invoice", "docstatus": 0, "grand_total": 800},
					{"doctype": "Sales Invoice", "docstatus": 1, "rounded_total": 1000, "grand_total": 1000.4},
				]
			),
			1000,
		)
		board = build_pipeline(
			[
				{
					"customer": "Radha",
					"customer_name": "Radha",
					"primary_achieved": 1000,
					"primary_target": 5000,
					"orders": [order(kind="quotation", name="QTN-R", date="2026-12-01", docstatus=1, status="Open", amount=9000)],
				}
			],
			TODAY,
			*MONTH,
		)
		card = {row["key"]: row for row in board["stages"]}["quotation"]["cards"][0]
		self.assertEqual(card["primary"]["achieved"], 1000)
		self.assertNotEqual(card["primary"]["achieved"], 10000)

	def test_invoice_payment_details_and_settlement_lock(self):
		open_bill = build_invoice_payment_details(
			{
				"name": "SI-1",
				"customer": "Radha",
				"customer_name": "Radha Traders",
				"posting_date": "2026-12-01",
				"due_date": "2026-12-15",
				"rounded_total": 107071,
				"grand_total": 107071.4,
				"net_total": 90738,
				"outstanding_amount": 107071,
			},
			[],
			[],
		)
		self.assertEqual(open_bill["effective_total"], 107071)
		self.assertEqual(open_bill["collected"], 0)
		paid_row = build_invoice_payment_details(
			{"name": "SI/2026/27/335", "outstanding_amount": 0, "rounded_total": 60000},
			[
				{
					"name": "ACC-PAY-2026-00001",
					"posting_date": "2026-12-15",
					"mode_of_payment": "",
					"reference_no": "",
					"account_type": "Cash",
					"allocated": 60000,
				}
			],
			[],
		)
		self.assertEqual(paid_row["payments"][0]["mode"], "Cash")
		self.assertEqual(paid_row["payments"][0]["reference"], "ACC-PAY-2026-00001")
		self.assertEqual(open_bill["pending"], 107071)
		self.assertEqual(open_bill["percent"], 0)
		self.assertFalse(open_bill["settled"])
		self.assertIn("still pending", payment_exit_error("payment", "clear", 107071))
		with self.assertRaises(ValueError):
			stage_transition({"doctype": "Sales Invoice", "name": "SI-1", "stage": "payment", "outstanding": 107071}, "clear", TODAY)
		with self.assertRaises(ValueError):
			stage_transition({"doctype": "Sales Invoice", "name": "SI-1", "stage": "payment", "outstanding": 57071}, "invoiced", TODAY)

		settled = build_invoice_payment_details(
			{
				"name": "SI-2",
				"customer": "Radha",
				"posting_date": "2026-12-01",
				"due_date": "2026-12-15",
				"rounded_total": 1000,
				"grand_total": 1000,
				"outstanding_amount": 0,
			},
			[{"name": "PE-1", "posting_date": "2026-12-02", "mode_of_payment": "Cash", "reference_no": "UPI1", "allocated": 400}],
			[{"name": "SI-RET", "posting_date": "2026-12-03", "rounded_total": 600, "grand_total": 600}],
		)
		self.assertEqual(settled["collected"], 1000)
		self.assertEqual(settled["credit_notes_total"], 600)
		self.assertEqual(settled["payments"][0]["voucher"], "PE-1")
		self.assertEqual(settled["credit_notes"][0]["amount"], 600)
		self.assertTrue(settled["settled"])
		self.assertEqual(payment_exit_error("payment", "clear", 0), "")
		self.assertEqual(payment_exit_error("payment", "clear", 0.4), "")
		archived = stage_transition({"doctype": "Sales Invoice", "name": "SI-2", "stage": "payment", "outstanding": 0.4}, "clear", TODAY)
		self.assertTrue(archived["archived"])
		self.assertEqual(archived["fields"]["custom_pipeline_stage"], "archived")
		hidden = derive_order(order(kind="invoice", name="SI-2", date="2026-12-01", outstanding=0, pipeline_stage="archived"), TODAY)
		self.assertIsNone(hidden)
		records = (PACKAGE / "pipeline_records.py").read_text()
		self.assertIn("def invoice_payment_details", records)
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertIn("invoice_payment_details", page)
		self.assertIn("Collected", page)
		self.assertIn("applyOptimisticMove", page)
		self.assertNotIn("loadPipeline();", page.split("function moveStage", 1)[1].split("function openInvoicePayments", 1)[0])


class StageRuleTests(unittest.TestCase):
	def test_invoice_requires_goods_ready_and_a_submitted_invoice(self):
		source = {"doctype": "Sales Order", "name": "SO-1", "stage": "sales_order"}
		blocked = validate_stage_move(source, "invoiced")
		self.assertFalse(blocked["ok"])
		self.assertIn("goods ready", blocked["error"])
		ready = dict(source, goods_ready=1, goods_ready_date="2026-12-01")
		missing = validate_stage_move(ready, "invoiced")
		self.assertFalse(missing["ok"])
		self.assertTrue(missing["offer_invoice"])
		self.assertIn("submitted sales invoice", missing["error"])
		with self.assertRaises(ValueError):
			stage_transition(ready, "invoiced", TODAY)
		moved = stage_transition(dict(ready, has_submitted_invoice=1), "invoiced", TODAY)
		self.assertEqual(moved["target"], "invoiced")
		self.assertEqual(moved["create"], "")

	def test_forward_skip_is_blocked_and_backward_is_allowed(self):
		source = {"doctype": "Sales Order", "name": "SO-1", "stage": "sales_order"}
		self.assertFalse(validate_stage_move(source, "dispatched")["ok"])
		back = validate_stage_move(
			{"doctype": "Sales Order", "stage": "invoiced", "has_submitted_invoice": 1, "goods_ready": 1},
			"sales_order",
		)
		self.assertTrue(back["ok"])
		self.assertTrue(back["backward"])
		moved = stage_transition(back and {"doctype": "Sales Order", "name": "SO-1", "stage": "invoiced"}, "sales_order", TODAY)
		self.assertEqual(moved["target"], "sales_order")

	def test_goods_ready_takes_a_date_or_stays_scheduled(self):
		source = {"doctype": "Sales Order", "name": "SO-1", "stage": "sales_order"}
		with self.assertRaises(ValueError):
			stage_transition(source, "goods_ready", TODAY)
		dated = stage_transition(dict(source, goods_ready_date="2026-12-14"), "goods_ready", TODAY)
		self.assertEqual(dated["target"], "goods_ready")
		self.assertEqual(dated["fields"]["custom_goods_ready_date"], "2026-12-14")
		scheduled = stage_transition(dict(source, scheduled_date="2026-12-20"), "goods_ready", TODAY)
		self.assertEqual(scheduled["target"], "sales_order")
		self.assertEqual(scheduled["fields"]["custom_goods_ready_scheduled_date"], "2026-12-20")
		self.assertNotIn("custom_goods_ready", scheduled["fields"])

	def test_dispatch_date_is_required_and_eway_may_be_blank(self):
		source = {
			"doctype": "Sales Invoice",
			"name": "SI-1",
			"stage": "invoiced",
			"has_submitted_invoice": 1,
			"goods_ready": 1,
			"goods_ready_date": "2026-12-01",
		}
		with self.assertRaises(ValueError):
			stage_transition(source, "dispatched", TODAY)
		moved = stage_transition(dict(source, dispatch_date="2026-12-14"), "dispatched", TODAY)
		self.assertEqual(moved["target"], "dispatched")
		self.assertEqual(moved["fields"]["custom_dispatch_date"], "2026-12-14")
		self.assertNotIn("custom_eway_bill_no", moved["fields"])
		with_bill = stage_transition(dict(source, dispatch_date="2026-12-14", eway_bill="123", vehicle_no="BR01"), "dispatched", TODAY)
		self.assertEqual(with_bill["fields"]["custom_eway_bill_no"], "123")
		self.assertEqual(with_bill["fields"]["custom_vehicle_no"], "BR01")

	def test_payments_next_writes_nothing_until_the_dialog_is_submitted(self):
		plan = stage_transition(
			{
				"doctype": "Sales Invoice",
				"name": "SI/2026/27/336",
				"stage": "payment",
				"customer": "SHREE BALAJI ENTERPRISES",
				"outstanding": 99096,
			},
			"",
			TODAY,
		)
		self.assertEqual(plan["target"], "payment")
		self.assertEqual(plan["action"], "receive_payment")
		self.assertEqual(plan["create"], "")
		self.assertEqual(plan["fields"]["custom_pipeline_stage"], "payment")
		self.assertEqual(plan["fields"]["custom_pipeline_stage_on"], TODAY.isoformat())
		self.assertNotIn("custom_goods_ready", plan["fields"])
		self.assertFalse(persists_before_dialog(plan))
		assumed = stage_transition(
			{
				"doctype": "Sales Invoice",
				"name": "SI/2026/27/336",
				"stage": "invoiced",
				"has_submitted_invoice": 1,
				"goods_ready": 1,
				"goods_ready_date": "2026-12-01",
				"dispatch_date": "2026-12-14",
			},
			"",
			TODAY,
		)
		self.assertEqual(assumed["target"], "dispatched")
		self.assertEqual(assumed["create"], "Delivery Note")
		self.assertEqual(assumed["action"], "")
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		move = page.split("function moveStage", 1)[1].split("function askGoodsReady", 1)[0]
		payment = move.split('dest === "payment"', 1)[1].split('dest === "invoiced"', 1)[0]
		self.assertIn("openPayment(card)", payment)
		self.assertNotIn("sendMove", payment)
		self.assertNotIn("make_pipeline_move", move)
		goods = page.split("function askGoodsReady", 1)[1].split("function askDispatch", 1)[0]
		self.assertLess(goods.index("primary_action(values)"), goods.rindex("sendMove"))
		dispatch = page.split("function askDispatch", 1)[1].split("function offerInvoice", 1)[0]
		self.assertIn("dispatch_hints", dispatch)
		self.assertLess(dispatch.index("primary_action(values)"), dispatch.rindex("sendMove"))
		offer = page.split("function offerInvoice", 1)[1].split("function sendMove", 1)[0]
		self.assertLess(offer.index("primary_action()"), offer.index("draft_sales_invoice"))
		self.assertNotIn("make_pipeline_move", offer)
		records = (PACKAGE / "pipeline_records.py").read_text()
		body = records.split("def make_pipeline_move", 1)[1].split("def _move_result", 1)[0]
		self.assertLess(body.index("persists_before_dialog"), body.index("db_set"))

	def test_cards_keep_the_recorded_dates(self):
		waiting = derive_order(order(kind="sales_order", name="SO-WAIT", date="2026-12-01", scheduled_date="2026-11-30"), TODAY)
		self.assertEqual(waiting["stage"], "sales_order")
		self.assertTrue(waiting["scheduled_overdue"])
		packed = derive_order(
			order(
				kind="sales_order",
				name="SO-OUT",
				date="2026-12-01",
				goods_ready=1,
				goods_ready_date="2026-12-02",
				dispatched=1,
				dn_docstatus=1,
				dispatch_date="2026-12-03",
				eway_bill="",
			),
			TODAY,
		)
		self.assertEqual(packed["goods_ready_date"], date(2026, 12, 2))
		self.assertEqual(packed["dispatch_date"], date(2026, 12, 3))
		self.assertTrue(packed["eway_pending"])
		self.assertEqual(eway_defaults({"ewaybill": "111", "vehicle_no": "BR1"}, {"ewaybill": "222"})["eway_bill"], "111")
		self.assertEqual(eway_defaults({}, {"eway_bill_no": "222", "vehicle_no": "MH1"}), {"eway_bill": "222", "vehicle_no": "MH1"})
		names = {row["fieldname"] for row in ORDER_TRACK_FIELDS}
		self.assertIn("custom_goods_ready_date", names)
		self.assertIn("custom_goods_ready_scheduled_date", names)
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertIn("goods_ready", page.split("PIPE_FLOW", 1)[1][:120])
		self.assertIn("Create invoice", page)
		self.assertIn("E-way pending", page)
		self.assertIn("Dispatch date", page)


def _bill(doctype, name, customer, amount, docstatus=1):
	return {
		"doctype": doctype,
		"name": name,
		"customer": customer,
		"customer_name": customer,
		"amount": amount,
		"docstatus": docstatus,
	}


if __name__ == "__main__":
	unittest.main()
