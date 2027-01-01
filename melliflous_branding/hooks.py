app_name = "melliflous_branding"
app_title = "Melliflous Branding"
app_publisher = "Melliflous"
app_description = "Desk branding for Melliflous Group on Frappe v16"
app_email = "developers@melliflous.com"
app_license = "MIT"

required_apps = ["frappe"]

# Tiles declared for the v16 apps screen. Boot copies only the first entry of an
# installed app into the grid. Quick Actions is not a tile: the six cards on the
# home screen are that desk. Distributor 360 is still placed from boot_session,
# because this entry is the one the grid copies and a second entry would be ignored.
add_to_apps_screen = [
	{
		"name": "distributor_360",
		"logo": "/assets/melliflous_branding/images/distributor_360.png",
		"title": "Distributor 360",
		"route": "/desk/distributor-360",
		"has_permission": "melliflous_branding.access.can_show_distributor_360",
		"sequence_id": 13,
	},
]

# Includes in <head> of desk.html (styles in head, script at the end of body).
# desk_tiles.js is its own file so a cached quick_actions.js cannot hide the tiles.
# The query is bumped when the desk theme changes. The theme is also injected
# from desk_theme.js, because a cached app_include_css file has shipped stale
# rules after a deploy. No bench build is required.
DESK_ASSET_VERSION = "20261218a"
# Distributor 360 page script is returned by getpage. ?v=20261216pipe
app_include_css = [
	f"/assets/melliflous_branding/css/melliflous_branding.css?v={DESK_ASSET_VERSION}",
	f"/assets/melliflous_branding/css/desk_theme.css?v={DESK_ASSET_VERSION}",
	f"/assets/melliflous_branding/css/recipes.css?v={DESK_ASSET_VERSION}",
	"/assets/melliflous_branding/css/hisab_theme.css?v=20261214desk",
	# Selectors are under .hisab-ui. No page uses that class yet.
	"/assets/melliflous_branding/css/hisab_ui.css?v=20261215pay",
]
app_include_js = [
	f"/assets/melliflous_branding/js/melliflous_branding.js?v={DESK_ASSET_VERSION}",
	f"/assets/melliflous_branding/js/quick_actions.js?v={DESK_ASSET_VERSION}",
	f"/assets/melliflous_branding/js/desk_tiles.js?v={DESK_ASSET_VERSION}",
	"/assets/melliflous_branding/js/desk_theme.js?v=20261216speed",
	"/assets/melliflous_branding/js/hisab_colours.js?v=20261214erp",
	"/assets/melliflous_branding/js/payment_allocate.js?v=20261215pay2",
	"/assets/melliflous_branding/js/hisab_sidebar.js?v=20261216speed",
	"/assets/melliflous_branding/js/payment_history.js?v=20261214hist",
	"/assets/melliflous_branding/js/hisab_routes.js?v=20261213hisab",
	"/assets/melliflous_branding/js/command_home.js?v=20261215launch",
	"/assets/melliflous_branding/js/receive_payment.js?v=20261214hist",
	f"/assets/melliflous_branding/js/download_pdf.js?v={DESK_ASSET_VERSION}",
	f"/assets/melliflous_branding/js/attendance_panel.js?v={DESK_ASSET_VERSION}",
	f"/assets/melliflous_branding/js/dispatch.js?v={DESK_ASSET_VERSION}",
	# HSN warnings. Own file so the desk theme and invoice naming stay untouched.
	"/assets/melliflous_branding/js/hsn_guard.js?v=20261211hsn",
	# Loaded last. Pages do not call it yet. A throw inside the file stays in its own try/catch.
	f"/assets/melliflous_branding/js/hisab_ui.js?v={DESK_ASSET_VERSION}",
]

# Desk boot. sessions.get calls extend_bootinfo on every boot, including a
# cached one. boot.get_bootinfo still calls boot_session. Register both.
extend_bootinfo = ["melliflous_branding.boot.boot_session"]
boot_session = ["melliflous_branding.boot.boot_session"]

# iOS reads apple-touch-icon from the document HTML. Desk has no head-include
# hook, so the tags are inserted into the /desk response here.
after_request = ["melliflous_branding.boot.inject_pwa_head"]
before_request = ["melliflous_branding.card_access_records.guard_request"]

# Desk opens a page with get_doc("Page"), which needs System Manager.
# Sales Manager and Sales User are on the page roles, so load it that way.
# distributor-360 without those roles is a stub page, not a 403. Other pages are unchanged.
override_whitelisted_methods = {
	"frappe.desk.desk_page.getpage": "melliflous_branding.page_access.getpage",
}

# Home/Team Files is created on install and again on every migrate if it is
# missing. The same migrate gives Raven User to enabled desk users when that
# role exists.
# Loaded from a module that does not import the rest of the app. The setup
# itself is queued, so a slow or broken step cannot fail this migrate.
after_install = "melliflous_branding.migrate_hook.after_install"
after_migrate = ["melliflous_branding.migrate_hook.after_migrate"]

# A file saved into Team Files is forced private before Frappe writes it.
# Selling documents refuse a Blocked or Blacklisted customer. Unblock first.
doc_events = {
	"File": {
		"before_validate": "melliflous_branding.team_files.keep_team_file_private",
	},
	"Customer": {
		"validate": [
			"melliflous_branding.company_records.prepare_customer_company",
			"melliflous_branding.customer_records.validate_customer",
			"melliflous_branding.division_records.apply_division",
		],
		"on_update": "melliflous_branding.customer_records.remember_billing_change",
	},
	"Sales Invoice": {
		"before_insert": "melliflous_branding.invoice_number_records.prepare_invoice_number",
		"autoname": "melliflous_branding.invoice_number_records.assign_invoice_number",
		"validate": [
			"melliflous_branding.customer_records.block_selling",
			"melliflous_branding.division_records.apply_division",
			"melliflous_branding.invoice_number_records.validate_invoice_number",
			"melliflous_branding.hsn_records.validate_document",
		],
		"on_update": [
			"melliflous_branding.invoice_number_records.sync_invoice_number",
			"melliflous_branding.pipeline_records.note_pipeline_document",
			"melliflous_branding.hisab_events.publish_doc_changed",
		],
		"on_submit": [
			"melliflous_branding.inline_payment_records.settle_on_submit",
			"melliflous_branding.pipeline_records.note_pipeline_document",
			"melliflous_branding.hisab_events.publish_doc_changed",
		],
		"on_cancel": [
			"melliflous_branding.pipeline_records.note_pipeline_document",
			"melliflous_branding.hisab_events.publish_doc_changed",
			"melliflous_branding.bill_lock_records.log_cancel",
		],
		"before_rename": [
			"melliflous_branding.bill_lock_records.guard_rename",
			"melliflous_branding.invoice_admin_records.guard_rename",
		],
		"after_rename": "melliflous_branding.invoice_admin_records.log_rename",
		"before_cancel": "melliflous_branding.bill_lock_records.guard_cancel",
		"before_update_after_submit": "melliflous_branding.bill_lock_records.guard_update_after_submit",
		"before_insert": "melliflous_branding.bill_lock_records.guard_amend",
		"on_trash": "melliflous_branding.invoice_admin_records.guard_delete",
	},
	"Purchase Invoice": {
		"validate": [
			"melliflous_branding.division_records.apply_division",
			"melliflous_branding.hsn_records.validate_document",
		],
		"on_update": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"on_submit": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"before_rename": [
			"melliflous_branding.bill_lock_records.guard_rename",
			"melliflous_branding.invoice_admin_records.guard_rename",
		],
		"after_rename": "melliflous_branding.invoice_admin_records.log_rename",
		"before_cancel": "melliflous_branding.bill_lock_records.guard_cancel",
		"on_cancel": [
			"melliflous_branding.hisab_events.publish_doc_changed",
			"melliflous_branding.bill_lock_records.log_cancel",
		],
		"before_update_after_submit": "melliflous_branding.bill_lock_records.guard_update_after_submit",
		"before_insert": "melliflous_branding.bill_lock_records.guard_amend",
		"on_trash": "melliflous_branding.invoice_admin_records.guard_delete",
	},
	"Sales Order": {
		"validate": [
			"melliflous_branding.customer_records.block_selling",
			"melliflous_branding.division_records.apply_division",
			"melliflous_branding.hsn_records.validate_document",
		],
		"on_update": "melliflous_branding.pipeline_records.note_pipeline_document",
		"on_submit": "melliflous_branding.pipeline_records.note_pipeline_document",
		"on_cancel": "melliflous_branding.pipeline_records.note_pipeline_document",
	},
	"Quotation": {
		"validate": [
			"melliflous_branding.customer_records.block_selling",
			"melliflous_branding.division_records.apply_division",
			"melliflous_branding.hsn_records.validate_document",
		],
		"on_update": "melliflous_branding.pipeline_records.note_pipeline_document",
		"on_submit": "melliflous_branding.pipeline_records.note_pipeline_document",
		"on_cancel": "melliflous_branding.pipeline_records.note_pipeline_document",
	},
	"Delivery Note": {
		"validate": [
			"melliflous_branding.customer_records.block_selling",
			"melliflous_branding.division_records.apply_division",
			"melliflous_branding.hsn_records.validate_document",
			"melliflous_branding.pipeline_records.note_pipeline_document",
		],
		"on_update": [
			"melliflous_branding.pipeline_records.note_pipeline_document",
			"melliflous_branding.hisab_events.publish_doc_changed",
		],
		"on_submit": [
			"melliflous_branding.pipeline_records.note_pipeline_document",
			"melliflous_branding.hisab_events.publish_doc_changed",
		],
		"on_cancel": [
			"melliflous_branding.pipeline_records.note_pipeline_document",
			"melliflous_branding.hisab_events.publish_doc_changed",
		],
	},
	"Payment Entry": {
		"before_validate": "melliflous_branding.payment_records.compat_payment_accounts",
		"validate": "melliflous_branding.division_records.apply_division",
		"on_update": [
			"melliflous_branding.pipeline_records.note_pipeline_document",
			"melliflous_branding.payment_sync_records.sync_party_payment",
			"melliflous_branding.hisab_events.publish_doc_changed",
		],
		"on_submit": [
			"melliflous_branding.pipeline_records.note_pipeline_document",
			"melliflous_branding.payment_sync_records.sync_party_payment",
			"melliflous_branding.hisab_events.publish_doc_changed",
		],
		"on_cancel": [
			"melliflous_branding.pipeline_records.note_pipeline_document",
			"melliflous_branding.payment_sync_records.sync_party_payment",
			"melliflous_branding.hisab_events.publish_doc_changed",
			"melliflous_branding.bill_lock_records.log_cancel",
		],
		"before_rename": "melliflous_branding.bill_lock_records.guard_rename",
		"before_cancel": "melliflous_branding.bill_lock_records.guard_cancel",
		"before_update_after_submit": "melliflous_branding.bill_lock_records.guard_update_after_submit",
		"before_insert": "melliflous_branding.bill_lock_records.guard_amend",
		"on_trash": "melliflous_branding.invoice_admin_records.guard_delete",
	},
	"Journal Entry": {
		"on_update": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"on_submit": [
			"melliflous_branding.payment_sync_records.sync_party_payment",
			"melliflous_branding.hisab_events.publish_doc_changed",
		],
		"on_cancel": [
			"melliflous_branding.payment_sync_records.sync_party_payment",
			"melliflous_branding.hisab_events.publish_doc_changed",
		],
	},
	"Pick List": {
		"on_update": "melliflous_branding.pipeline_records.note_pipeline_document",
		"on_submit": "melliflous_branding.pipeline_records.note_pipeline_document",
		"on_cancel": "melliflous_branding.pipeline_records.note_pipeline_document",
	},
	"Item": {
		"validate": [
			"melliflous_branding.division_records.apply_division",
			"melliflous_branding.hsn_records.validate_item",
		]
	},
	"Purchase Order": {"validate": "melliflous_branding.division_records.apply_division"},
	"Stock Entry": {
		"validate": "melliflous_branding.recipe_records.guard_recipe_stock",
		"on_update": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"on_submit": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"on_cancel": ["melliflous_branding.hisab_events.publish_doc_changed"],
	},
	"Stock Reconciliation": {
		"on_update": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"on_submit": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"on_cancel": ["melliflous_branding.hisab_events.publish_doc_changed"],
	},
	"Van Daily Report": {
		"validate": "melliflous_branding.van_records.prepare_report",
		"on_update": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"on_submit": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"on_cancel": ["melliflous_branding.hisab_events.publish_doc_changed"],
	},
	"Cash Transfer": {
		"on_update": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"on_submit": ["melliflous_branding.hisab_events.publish_doc_changed"],
		"on_cancel": ["melliflous_branding.hisab_events.publish_doc_changed"],
	},
	"Daily Task Report": {
		"validate": "melliflous_branding.team_records.prepare_daily_task",
	},
	"Place Pin": {
		"validate": "melliflous_branding.team_records.prepare_place_pin",
	},
}

doctype_js = {
	"Customer": "public/js/customer.js",
	"Sales Invoice": [
		"public/js/invoice_admin.js",
		"public/js/invoice_number.js",
		"public/js/sales_invoice_fast.js",
	],
	"Van Daily Report": "public/js/van_daily_report.js",
	"Daily Task Report": "public/js/daily_task_report.js",
	"Purchase Invoice": "public/js/invoice_admin.js",
	"Payment Entry": ["public/js/invoice_admin.js", "public/js/payment_entry.js"],
	"Employee Checkin": "public/js/employee_checkin.js",
	"Van": "public/js/van.js",
	"Field Task": "public/js/field_task.js",
}
doctype_list_js = {
	"Customer": "public/js/customer_list.js",
	"Sales Invoice": "public/js/invoice_admin_list.js",
	"Purchase Invoice": "public/js/invoice_admin_list.js",
	"Payment Entry": "public/js/invoice_admin_list.js",
	"Employee Checkin": "public/js/employee_checkin_list.js",
	"Van": "public/js/van_list.js",
}

# Custom fields are created in after_migrate, not here. Importing them as
# fixtures fails the first migrate: the column is committed, then a later
# field in the same file errors, and the retry is the one that finishes.
fixtures = [
	{"doctype": "HSN Category Map"},
]

jinja = {
	"methods": [
		"melliflous_branding.gst_invoice_records.gst_tax_invoice",
		"melliflous_branding.payment_history_records.payment_voucher",
	],
}

# Customer primary targets. The daily job rewrites achieved amount, gap, percent,
# and status. Sales User is limited to the targets they own.
scheduler_events = {
	"daily": [
		"melliflous_branding.target_records.refresh_primary_targets",
	],
	# 19:00 on the site clock. Desk notification to AJ only. Staff are not emailed.
	"cron": {
		"0 19 * * *": [
			"melliflous_branding.team_records.remind_missing_reports",
		],
	},
}

permission_query_conditions = {
	"Customer": "melliflous_branding.company_records.customer_permission_query",
	"Sales Invoice": "melliflous_branding.card_access_records.invoice_permission_query",
	"Sales Order": "melliflous_branding.card_access_records.sales_order_permission_query",
	"Quotation": "melliflous_branding.card_access_records.quotation_permission_query",
	"Payment Entry": "melliflous_branding.card_access_records.payment_permission_query",
	"Customer Primary Target": "melliflous_branding.target_records.get_permission_query_conditions",
	"Distributor Profile": "melliflous_branding.card_access_records.distributor_profile_query",
	"Distributor Visit": "melliflous_branding.card_access_records.distributor_visit_query",
	"Distributor Stock Statement": "melliflous_branding.card_access_records.distributor_statement_query",
	"Distributor Complaint": "melliflous_branding.card_access_records.distributor_complaint_query",
	"Distributor Benefit": "melliflous_branding.card_access_records.distributor_benefit_query",
	"Van": "melliflous_branding.card_access_records.van_card_query",
	"Van Daily Report": "melliflous_branding.card_access_records.van_report_card_query",
	"Cash Transfer": "melliflous_branding.card_access_records.cash_card_query",
	"Van Beat": "melliflous_branding.card_access_records.beat_card_query",
	"Van Monthly Target": "melliflous_branding.van_records.monthly_target_permission_query",
	"Field Task": "melliflous_branding.field_task_records.task_permission_query",
	"Daily Task Report": "melliflous_branding.card_access_records.task_card_query",
	"Place Pin": "melliflous_branding.card_access_records.pin_card_query",
	"Checkin Request": "melliflous_branding.card_access_records.checkin_card_query",
	"Desk Note": "melliflous_branding.desk_home_records.desk_note_query",
	"Meeting Minutes": "melliflous_branding.desk_home_records.meeting_query",
}

has_permission = {
	"Customer": "melliflous_branding.company_records.has_customer_permission",
	"Sales Invoice": "melliflous_branding.card_access_records.has_invoice_permission",
	"Sales Order": "melliflous_branding.card_access_records.has_sales_order_permission",
	"Quotation": "melliflous_branding.card_access_records.has_quotation_permission",
	"Payment Entry": "melliflous_branding.card_access_records.has_payment_permission",
	"Customer Primary Target": "melliflous_branding.target_records.has_target_permission",
	"Distributor Profile": "melliflous_branding.card_access_records.has_distributor_profile_permission",
	"Distributor Visit": "melliflous_branding.card_access_records.has_distributor_visit_permission",
	"Distributor Stock Statement": "melliflous_branding.card_access_records.has_distributor_statement_permission",
	"Distributor Complaint": "melliflous_branding.card_access_records.has_distributor_complaint_permission",
	"Distributor Benefit": "melliflous_branding.card_access_records.has_distributor_benefit_permission",
	"Van": "melliflous_branding.card_access_records.has_van_card_permission",
	"Van Daily Report": "melliflous_branding.card_access_records.has_van_card_permission",
	"Cash Transfer": "melliflous_branding.card_access_records.has_van_card_permission",
	"Van Beat": "melliflous_branding.card_access_records.has_van_card_permission",
	"Van Monthly Target": "melliflous_branding.van_records.has_monthly_target_permission",
	"Field Task": "melliflous_branding.field_task_records.has_task_permission",
	"Daily Task Report": "melliflous_branding.card_access_records.has_task_card_permission",
	"Place Pin": "melliflous_branding.card_access_records.has_pin_card_permission",
	"Checkin Request": "melliflous_branding.card_access_records.has_checkin_card_permission",
	"Employee Checkin": "melliflous_branding.card_access_records.has_checkin_doctype_permission",
	"Work Location": "melliflous_branding.card_access_records.has_work_location_permission",
	"Desk Note": "melliflous_branding.desk_home_records.has_desk_note_permission",
	"Meeting Minutes": "melliflous_branding.desk_home_records.has_meeting_permission",
}
