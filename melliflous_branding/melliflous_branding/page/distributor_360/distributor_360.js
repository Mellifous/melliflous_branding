// Distributor 360. Frappe evals this file when the page opens. The body is drawn
// here, and a failed call is written into the page instead of failing silently.
// ?v=20261217b
(function () {
	const API = "melliflous_branding.distributor_records";
	const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
	const TABS = [
		["invoices", "Invoices"],
		["draft_invoices", "Draft invoices"],
		["credit_notes", "Credit Notes"],
		["quotations", "Quotations"],
		["sales_orders", "Sales Orders"],
		["payments", "Payments"],
		["visits", "Visits"],
		["statements", "Stock Statements"],
		["complaints", "Complaints"],
	];
	const EMPTY_BILLING = "₹0 — no submitted invoices yet";

	function canReceivePayment() {
		return !!(window.frappe && frappe.model && frappe.model.can_create && frappe.model.can_create("Payment Entry"));
	}

	// The desk often keeps an old copy of app_include_css after a pull. The page
	// script is what actually updates, so the rules travel with it.
	const PAGE_STYLE = `
/* Distributor 360. Light desk theme, cards stack on a phone. */
.melliflous-quick.melliflous-360 {
	max-width: min(76rem, 100%);
	overflow-x: hidden;
	color: #1c1917;
}
.melliflous-360 .toolbar {
	display: grid;
	grid-template-columns: 1fr 1fr;
	gap: 12px;
	margin-top: 8px;
}
.melliflous-360 .growth-row {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	gap: 12px;
	margin-top: 8px;
}
.melliflous-360 .growth-row .form-control {
	max-width: 8rem;
}
.melliflous-360 .pill {
	border: 0;
	border-radius: 999px;
	min-height: 44px;
	padding: 0 16px;
	color: #fff;
	font-weight: 700;
	cursor: pointer;
}
.melliflous-360 .pill.visit { background: #2f6fdb; }
.melliflous-360 .pill.quote { background: #e07a1f; }
.melliflous-360 .pill.stock { background: #0e8f8a; }
.melliflous-360 .pill.complaint { background: #c0392b; }
.melliflous-360 .pill.target { background: #1f9d55; }
.melliflous-360 .band {
	margin-top: 16px;
	padding: 20px 22px;
	border-radius: 18px;
	background: linear-gradient(120deg, #C8102E 0%, #7A0019 100%);
	color: #fff;
}
.melliflous-360 .band-title {
	font-size: 1.6rem;
	font-weight: 800;
	line-height: 1.2;
}
.melliflous-360 .band-people {
	display: flex;
	flex-wrap: wrap;
	gap: 16px;
	margin-top: 12px;
}
.melliflous-360 .person-label {
	display: block;
	font-size: 0.75rem;
	letter-spacing: 0.04em;
	text-transform: uppercase;
	opacity: 0.85;
}
.melliflous-360 .band-head {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
}
.melliflous-360 .person-value {
	font-weight: 700;
}
.melliflous-360 .pill.edit-profile {
	margin-top: 0;
	background: #fff;
	color: #7A0019;
	min-height: 44px;
}
.melliflous-360 .person-unset {
	display: inline-flex;
	align-items: center;
	min-height: 44px;
	padding: 0;
	border: 0;
	background: transparent;
	color: inherit;
	font: inherit;
	font-weight: 700;
	cursor: pointer;
	text-decoration: underline;
}
.melliflous-360 .status-pill {
	display: inline-block;
	margin-top: 14px;
	padding: 4px 12px;
	border-radius: 999px;
	background: rgba(255, 255, 255, 0.18);
	font-weight: 700;
}
.melliflous-360 .status-pill.is-off { background: rgba(0, 0, 0, 0.25); }
.melliflous-360 .band-note { margin: 10px 0 0; }
.melliflous-360 .band .pill { margin-top: 12px; }
.melliflous-360 .kpi-grid {
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(148px, 1fr));
	gap: 8px;
	margin-top: 12px;
}
.distributor-360-page .page-head {
	position: relative !important;
	top: auto !important;
	height: auto !important;
	z-index: 2;
	background: #f8f8f8 !important;
}
.distributor-360-page .page-actions,
.distributor-360-page .custom-actions {
	position: static !important;
}
.melliflous-360 .kpi {
	padding: 12px;
	border: 1px solid #eadfd8;
	border-radius: 14px;
	background: #fff;
	border-top: 4px solid #d6d3d1;
	min-height: 44px;
	width: 100%;
	text-align: left;
	font: inherit;
	color: inherit;
	cursor: pointer;
}
.melliflous-360 .kpi:hover { border-color: #a8a29e; }
.melliflous-360 .kpi:active { background: #f5f5f4; }
.melliflous-360 .subtap {
	display: inline-flex;
	align-items: center;
	min-height: 44px;
	margin-right: 8px;
	padding: 0 4px;
	border: 0;
	background: transparent;
	color: inherit;
	font: inherit;
	font-weight: 700;
	cursor: pointer;
}
.melliflous-360 .pill.bulk-apply {
	position: static;
	display: inline-flex;
	align-items: center;
	margin-top: 8px;
	z-index: 0;
}
.melliflous-360 .person-link {
	display: inline-flex;
	align-items: center;
	min-height: 44px;
	padding: 0;
	border: 0;
	background: transparent;
	color: inherit;
	font: inherit;
	font-weight: 700;
	cursor: pointer;
	text-decoration: underline;
}
.melliflous-360 .kpi.tone-green { border-top-color: #1f9d55; background: #f3fbf6; }
.melliflous-360 .kpi.tone-amber { border-top-color: #e07a1f; background: #fff8ef; }
.melliflous-360 .kpi.tone-red { border-top-color: #c0392b; background: #fdf4f3; }
.melliflous-360 .kpi.tone-teal { border-top-color: #0e8f8a; background: #f3fbfa; }
.melliflous-360 .kpi-head {
	display: flex;
	align-items: center;
	gap: 8px;
}
.melliflous-360 .kpi-icon {
	display: inline-flex;
	width: 28px;
	height: 28px;
	align-items: center;
	justify-content: center;
	border-radius: 8px;
	background: #f4f1ee;
	color: #6b1d2a;
}
.melliflous-360 svg {
	width: 18px !important;
	height: 18px !important;
	max-width: 18px;
	max-height: 18px;
}
.melliflous-360 .kpi-icon svg { width: 18px; height: 18px; }
.melliflous-360 .kpi .detail {
	margin-top: 4px;
	color: #57534e;
	font-size: 0.85rem;
}
.melliflous-360 .progress {
	height: 8px;
	margin-top: 10px;
	border-radius: 999px;
	background: #efe7e2;
	overflow: hidden;
}
.melliflous-360 .progress-bar {
	display: block;
	height: 100%;
	border-radius: 999px;
	background: #a8a29e;
}
.melliflous-360 .progress-bar.tone-green { background: #1f9d55; }
.melliflous-360 .progress-bar.tone-amber { background: #e07a1f; }
.melliflous-360 .progress-bar.tone-red { background: #c0392b; }
.melliflous-360 .panel {
	margin-top: 16px;
	padding: 14px 16px;
	border: 1px solid #eadfd8;
	border-radius: 16px;
	background: #fff;
}
.melliflous-360 .spark {
	display: flex;
	align-items: flex-end;
	gap: 8px;
	height: 88px;
	margin-top: 12px;
}
.melliflous-360 .spark-col {
	flex: 1;
	display: flex;
	flex-direction: column;
	align-items: center;
	height: 100%;
	justify-content: flex-end;
}
.melliflous-360 .spark-bar {
	display: block;
	width: 100%;
	max-width: 28px;
	border-radius: 6px 6px 2px 2px;
	background: #c0392b;
}
.melliflous-360 .spark-label {
	margin-top: 4px;
	font-size: 0.75rem;
	color: #57534e;
}
.melliflous-360 .badge {
	display: inline-block;
	padding: 2px 8px;
	border-radius: 999px;
	font-size: 0.8rem;
	font-weight: 700;
}
.melliflous-360 .badge.pace-fast { background: #e7f6ee; color: #135c36; }
.melliflous-360 .badge.pace-slow { background: #fff4e5; color: #9a4d00; }
.melliflous-360 .badge.pace-no-movement { background: #fde8e8; color: #8d1d1d; }
.melliflous-360 .timeline { display: flex; flex-direction: column; gap: 8px; }
.melliflous-360 .event {
	display: flex;
	gap: 10px;
	align-items: flex-start;
	padding: 10px 12px;
	border: 1px solid #eadfd8;
	border-radius: 12px;
	background: #fff;
}
.melliflous-360 .event-mark {
	flex: 0 0 auto;
	width: 28px;
	height: 28px;
	border-radius: 999px;
	color: #fff;
	font-weight: 800;
	line-height: 28px;
	text-align: center;
}
.melliflous-360 .kind-visit .event-mark { background: #2f6fdb; }
.melliflous-360 .kind-invoice .event-mark { background: #1f9d55; }
.melliflous-360 .kind-payment .event-mark { background: #1f9d55; }
.melliflous-360 .kind-order .event-mark { background: #0e8f8a; }
.melliflous-360 .kind-quotation .event-mark { background: #e07a1f; }
.melliflous-360 .kind-draft .event-mark { background: #78716c; }
.melliflous-360 .kind-complaint .event-mark { background: #c0392b; }
.melliflous-360 .kind-credit .event-mark { background: #7a45c4; }
.melliflous-360 .qpill-row { display: flex; flex-wrap: wrap; gap: 8px; margin: 8px 0; }
.melliflous-360 .qpill {
	display: inline-block;
	margin: 6px 8px 0 0;
	padding: 3px 10px;
	border-radius: 999px;
	font-size: 0.8rem;
	font-weight: 700;
	background: #e7e5e4;
	color: #44403c;
}
.melliflous-360 .qpill.tone-grey { background: #e7e5e4; color: #44403c; }
.melliflous-360 .qpill.tone-blue { background: #e8f0fc; color: #1d4e89; }
.melliflous-360 .qpill.tone-green { background: #e7f6ee; color: #135c36; }
.melliflous-360 .qpill.tone-red { background: #fde8e8; color: #8d1d1d; }
.melliflous-360 .legend-box {
	margin-top: 20px;
	padding: 12px 14px;
	border-radius: 14px;
	background: #faf7f5;
}
.melliflous-360 .legend-row {
	display: flex;
	gap: 8px;
	align-items: flex-start;
	margin-top: 6px;
}
.melliflous-360 .legend-dot {
	flex: 0 0 auto;
	width: 12px;
	height: 12px;
	margin-top: 4px;
	border-radius: 999px;
	background: #a8a29e;
}
.melliflous-360 .legend-dot.tone-green,
.melliflous-360 .legend-dot.tone-fast { background: #1f9d55; }
.melliflous-360 .legend-dot.tone-amber,
.melliflous-360 .legend-dot.tone-slow { background: #e07a1f; }
.melliflous-360 .legend-dot.tone-red,
.melliflous-360 .legend-dot.tone-still { background: #c0392b; }
@media (max-width: 720px) {
	.melliflous-360 .kpi-grid {
		grid-template-columns: 1fr;
	}
	.melliflous-360 .band-title { font-size: 1.35rem; }
}
.melliflous-360 .kpi .label {
	color: var(--ink-gray-7, #4b5563);
	font-size: 0.85rem;
}
.melliflous-360 .kpi .value {
	margin-top: 4px;
	font-size: 1.05rem;
	font-weight: 700;
	line-height: 1.3;
	overflow-wrap: anywhere;
}
.melliflous-360 .btn-row {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
	margin-top: 12px;
}
.melliflous-360 .btn-row .btn,
.melliflous-360 .btn-primary,
.melliflous-360 .btn-default {
	min-height: 44px;
}
.melliflous-360 .legend {
	display: flex;
	flex-wrap: wrap;
	gap: 16px;
	margin: 8px 0;
}
.melliflous-360 .swatch::before {
	content: "";
	display: inline-block;
	width: 12px;
	height: 12px;
	margin-right: 6px;
	border-radius: 999px;
	vertical-align: -1px;
}
.melliflous-360 .swatch.primary::before {
	background: #1f4d3a;
}
.melliflous-360 .swatch.secondary::before {
	background: #e07a1f;
}
.melliflous-360 .month-row {
	display: grid;
	grid-template-columns: 4.2rem 1fr;
	gap: 8px;
	align-items: center;
	margin-top: 6px;
}
.melliflous-360 .month-label {
	font-size: 0.85rem;
	color: var(--ink-gray-7, #4b5563);
}
.melliflous-360 .bar-track {
	display: flex;
	flex-direction: column;
	gap: 3px;
}
.melliflous-360 .bar-line {
	display: flex;
	align-items: center;
	gap: 8px;
	min-height: 14px;
}
.melliflous-360 .bar {
	display: block;
	height: 10px;
	border-radius: 999px;
	min-width: 0;
}
.melliflous-360 .bar.primary {
	background: #1f4d3a;
}
.melliflous-360 .bar.secondary {
	background: #e07a1f;
}
.melliflous-360 .bar-value {
	font-size: 0.8rem;
	color: var(--ink-gray-7, #4b5563);
}
.melliflous-360 .table-wrap {
	overflow-x: auto;
	margin-top: 8px;
}
.melliflous-360 table {
	width: 100%;
	border-collapse: collapse;
}
.melliflous-360 th,
.melliflous-360 td {
	padding: 6px 8px;
	border-bottom: 1px solid var(--border-color, #e5e7eb);
	text-align: left;
	font-size: 0.95rem;
	white-space: nowrap;
}
.melliflous-360 a.who {
	color: inherit;
	text-decoration: none;
}
.melliflous-360 .pill.is-on {
	box-shadow: inset 0 0 0 2px #fff, 0 0 0 2px #1c1917;
}
.melliflous-360 .pill.ghost {
	background: #fff;
	color: #1c1917;
	border: 1px solid #eadfd8;
}
.melliflous-360 .pill.ghost.is-on {
	background: #6b1d2a;
	color: #fff;
}
.melliflous-360 .mis-filters {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
	align-items: flex-end;
	margin-top: 12px;
}
.melliflous-360 .mis-filters[hidden] { display: none; }
.melliflous-360 .mis-filters .filter-slot {
	min-width: 10rem;
}
.melliflous-360 .search-input {
	min-height: 32px;
	min-width: 12rem;
}
.melliflous-360 .status-chip {
	display: inline-block;
	padding: 2px 8px;
	border-radius: 999px;
	font-weight: 700;
	font-size: 0.8rem;
}
.melliflous-360 .status-chip.is-on { background: #e7f6ee; color: #135c36; }
.melliflous-360 .status-chip.is-off { background: #fde8e8; color: #8d1d1d; }
.melliflous-360 .cell-red { color: #c0392b; font-weight: 700; }
.melliflous-360 .rag {
	display: inline-block;
	min-width: 3.2rem;
	padding: 2px 8px;
	border-radius: 999px;
	font-weight: 700;
	text-align: center;
}
.melliflous-360 .rag.tone-green { background: #e7f6ee; color: #135c36; }
.melliflous-360 .rag.tone-amber { background: #fff4e5; color: #9a4d00; }
.melliflous-360 .rag.tone-red { background: #fde8e8; color: #8d1d1d; }
.melliflous-360 .rag.tone-neutral { background: #e7e5e4; color: #44403c; }
.melliflous-360 tr.mis-row { cursor: pointer; }
.melliflous-360 tr.mis-row:hover { background: #faf7f5; }
.melliflous-360 th.sortable { cursor: pointer; }
.melliflous-360 .mini-spark {
	display: flex;
	align-items: flex-end;
	gap: 2px;
	height: 28px;
	width: 52px;
}
.melliflous-360 .mini-spark span {
	display: block;
	width: 6px;
	height: 4px;
	border-radius: 2px 2px 0 0;
	background: #c0392b;
}
@media (max-width: 720px) {
	.melliflous-360 .mis-filters { flex-direction: column; align-items: stretch; }
}
.melliflous-360 .block-pill {
	display: inline-block;
	margin-left: 8px;
	padding: 2px 10px;
	border-radius: 999px;
	background: #fff;
	color: #C8102E;
	font-weight: 800;
}
.melliflous-360 .doc-row {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
	align-items: center;
	padding: 8px 0;
	border-bottom: 1px solid #eadfd8;
}
.melliflous-360 .pipe-filters {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
	margin-top: 12px;
}
.melliflous-360 .pipe-filters .form-control { min-height: 44px; max-width: 16rem; }
.melliflous-360 .pipe-board {
	display: flex;
	gap: 12px;
	margin-top: 12px;
	overflow-x: auto;
	padding-bottom: 8px;
}
.melliflous-360 .pipe-col {
	flex: 0 0 15.5rem;
	display: flex;
	flex-direction: column;
	gap: 8px;
	min-width: 15.5rem;
	padding: 8px;
	border-radius: 16px;
	background: #f8fafc;
}
.melliflous-360 .pipe-col.stage-slate { background: #f1f5f9; }
.melliflous-360 .pipe-col.stage-blue { background: #eff6ff; }
.melliflous-360 .pipe-col.stage-indigo { background: #eef2ff; }
.melliflous-360 .pipe-col.stage-amber { background: #fffbeb; }
.melliflous-360 .pipe-col.stage-teal { background: #f0fdfa; }
.melliflous-360 .pipe-col.stage-green { background: #f0fdf4; }
.melliflous-360 .pipe-head {
	display: flex;
	flex-direction: column;
	gap: 2px;
	padding: 8px 10px;
	border-radius: 12px;
	color: #fff;
	font-weight: 800;
}
.melliflous-360 .pipe-head.stage-slate { background: #64748b; }
.melliflous-360 .pipe-head.stage-blue { background: #2563eb; }
.melliflous-360 .pipe-head.stage-indigo { background: #4f46e5; }
.melliflous-360 .pipe-head.stage-amber { background: #d97706; }
.melliflous-360 .pipe-head.stage-teal { background: #0f766e; }
.melliflous-360 .pipe-head.stage-green { background: #15803d; }
.melliflous-360 .pipe-count { font-size: 0.82rem; font-weight: 700; opacity: 0.95; }
.melliflous-360 .pipe-card {
	padding: 10px 12px;
	border-radius: 14px;
	background: #fff;
	border: 1px solid #e7e5e4;
	border-left-width: 4px;
	cursor: pointer;
}
.melliflous-360 .pipe-card.is-part { background: #dcfce7; border-color: #86efac; }
.melliflous-360 .pipe-card.is-overdue { border-color: #dc2626; box-shadow: inset 0 0 0 1px #dc2626; }
.melliflous-360 .pipe-name { font-weight: 800; }
.melliflous-360 .pipe-meta { margin-top: 4px; color: #44403c; font-size: 0.85rem; }
.melliflous-360 .pipe-stuck {
	display: inline-block;
	margin-left: 6px;
	padding: 1px 8px;
	border-radius: 999px;
	background: #dc2626;
	color: #fff;
	font-size: 0.72rem;
	font-weight: 800;
}
.melliflous-360 .pipe-quiet {
	display: inline-block;
	margin-left: 6px;
	padding: 1px 8px;
	border-radius: 999px;
	background: #f5f5f4;
	color: #57534e;
	font-size: 0.72rem;
	font-weight: 700;
}
.melliflous-360 .pipe-order {
	margin-top: 8px;
	padding: 6px 8px;
	border-radius: 10px;
	border-left: 4px solid #64748b;
	background: #fafaf9;
}
.melliflous-360 .pipe-order.stage-slate { border-left-color: #64748b; }
.melliflous-360 .pipe-order.stage-blue { border-left-color: #2563eb; }
.melliflous-360 .pipe-order.stage-indigo { border-left-color: #4f46e5; }
.melliflous-360 .pipe-order.stage-amber { border-left-color: #d97706; }
.melliflous-360 .pipe-order.stage-teal { border-left-color: #0f766e; }
.melliflous-360 .pipe-order.stage-green { border-left-color: #15803d; }
.melliflous-360 .pipe-order.stage-light-green { border-left-color: #16a34a; background: #dcfce7; }
.melliflous-360 .pipe-order.stage-overdue { border-left-color: #dc2626; }
.melliflous-360 .pipe-target { margin-top: 8px; }
.melliflous-360 .pipe-target-label { display: block; font-size: 0.75rem; font-weight: 700; color: #57534e; }
.melliflous-360 .pipe-track { height: 8px; margin-top: 4px; border-radius: 999px; background: #e7e5e4; overflow: hidden; }
.melliflous-360 .pipe-fill { display: block; height: 100%; border-radius: 999px; }
.melliflous-360 .pipe-fill.tone-red { background: #dc2626; }
.melliflous-360 .pipe-fill.tone-amber { background: #d97706; }
.melliflous-360 .pipe-fill.tone-green { background: #15803d; }
.melliflous-360 .pipe-target-pct { font-size: 0.75rem; font-weight: 700; }
.melliflous-360 .pipe-target-empty { font-size: 0.75rem; color: #78716c; }
.melliflous-360 .order-line {
	display: flex;
	gap: 10px;
	align-items: flex-start;
	margin-top: 8px;
	padding: 8px 10px;
	border-radius: 12px;
	background: #fff;
	border-left: 4px solid #64748b;
}
.melliflous-360 .order-line.stage-slate { border-left-color: #64748b; }
.melliflous-360 .order-line.stage-blue { border-left-color: #2563eb; }
.melliflous-360 .order-line.stage-indigo { border-left-color: #4f46e5; }
.melliflous-360 .order-line.stage-amber { border-left-color: #d97706; }
.melliflous-360 .order-line.stage-teal { border-left-color: #0f766e; }
.melliflous-360 .order-line.stage-green { border-left-color: #15803d; }
.melliflous-360 .order-line.stage-light-green { border-left-color: #16a34a; background: #dcfce7; }
.melliflous-360 .order-line.stage-overdue { border-left-color: #dc2626; }
@media (max-width: 720px) {
	.melliflous-360 .pipe-board { flex-direction: column; overflow-x: visible; }
	.melliflous-360 .pipe-col { flex: 1 1 auto; width: 100%; min-width: 0; }
}
.melliflous-360 .d360-strip { display: grid; grid-template-columns: repeat(auto-fit, minmax(8.5rem, 1fr)); gap: 10px; margin: 12px 0; }
.melliflous-360 .is-clickable,
.melliflous-360 .pipe-card,
.melliflous-360 .pipe-head,
.melliflous-360 .pipe-order,
.melliflous-360 .order-line,
.melliflous-360 .melliflous-card,
.melliflous-360 .d360-stat,
.melliflous-360 .d360-card,
.melliflous-360 tr.is-clickable { cursor: pointer; }
.melliflous-360 .pipe-card:hover,
.melliflous-360 .pipe-head:hover,
.melliflous-360 .order-line:hover,
.melliflous-360 .melliflous-card:hover,
.melliflous-360 .d360-stat:hover,
.melliflous-360 .d360-card:hover,
.melliflous-360 tr.is-clickable:hover { background: var(--fg-hover-color, #fff7ed); }
.melliflous-360 .d360-stat { background: var(--card-bg, var(--fg-color, #fffaf3)); color: var(--text-color, #1c1917); border: 1px solid var(--border-color, #ead9c8); border-radius: 16px; padding: 12px; min-height: 5.5rem; }
.melliflous-360 .d360-stat-label { display: block; font-size: 0.75rem; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-muted, #57534e); }
.melliflous-360 .d360-stat-value { display: block; margin-top: 6px; font-size: 1.55rem; line-height: 1.1; }
.melliflous-360 .d360-stat-note { display: block; margin-top: 4px; font-size: 0.85rem; }
.melliflous-360 .d360-stat.is-green { border-top: 4px solid #15803d; }
.melliflous-360 .d360-stat.is-amber { border-top: 4px solid #d97706; }
.melliflous-360 .d360-stat.is-red { border-top: 4px solid var(--melliflous-red, #c8102e); }
.melliflous-360 .d360-stat.is-blue { border-top: 4px solid #2563eb; }
.melliflous-360 .d360-stat.is-grey { border-top: 4px solid #78716c; }
.melliflous-360 .d360-banner { border-radius: 12px; padding: 10px 12px; font-weight: 700; }
.melliflous-360 .d360-banner.is-red { background: #fef2f2; color: #991b1b; }
.melliflous-360 .d360-tabs { display: flex; gap: 8px; overflow-x: auto; max-width: 100%; padding-bottom: 8px; margin: 8px 0 12px; -webkit-overflow-scrolling: touch; }
.melliflous-360 .d360-tab { flex: 0 0 auto; min-height: 44px; border-radius: 999px; border: 1px solid var(--border-color, #ead9c8); background: var(--card-bg, #fff); color: var(--text-color, #1c1917); padding: 0 14px; font-weight: 700; }
.melliflous-360 .d360-tab.is-on { background: var(--melliflous-red, #c8102e); color: #fff; border-color: transparent; }
.melliflous-360 .d360-head { display: flex; align-items: center; gap: 10px; }
.melliflous-360 .d360-icon { width: 36px; height: 36px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; background: #eff6ff; color: #1d4ed8; font-weight: 800; }
.melliflous-360 .d360-primary { min-height: 48px; }
.melliflous-360 .d360-cards { display: grid; gap: 10px; }
.melliflous-360 .d360-card { background: var(--card-bg, #fffaf3); color: var(--text-color, #1c1917); border: 1px solid var(--border-color, #ead9c8); border-radius: 16px; padding: 12px; }
.melliflous-360 .d360-card-title { border: 0; background: transparent; color: inherit; font-weight: 800; font-size: 1rem; padding: 0; text-align: left; }
.melliflous-360 .d360-pill { display: inline-flex; align-items: center; min-height: 28px; border-radius: 999px; padding: 0 10px; font-size: 0.8rem; font-weight: 700; margin-left: 8px; }
.melliflous-360 .d360-pill.is-green { background: #dcfce7; color: #166534; }
.melliflous-360 .d360-pill.is-amber { background: #fef3c7; color: #92400e; }
.melliflous-360 .d360-pill.is-red { background: #fee2e2; color: #991b1b; }
.melliflous-360 .d360-pill.is-blue { background: #dbeafe; color: #1e40af; }
.melliflous-360 .d360-pill.is-grey { background: #e7e5e4; color: #44403c; }
.melliflous-360 .d360-track { height: 12px; border-radius: 999px; background: var(--control-bg, #e7e5e4); overflow: hidden; }
.melliflous-360 .d360-fill { display: block; height: 100%; }
.melliflous-360 .d360-fill.is-green { background: #15803d; }
.melliflous-360 .d360-fill.is-amber { background: #d97706; }
.melliflous-360 .d360-fill.is-red { background: var(--melliflous-red, #c8102e); }
.melliflous-360 .d360-age { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin: 10px 0; }
.melliflous-360 .d360-age-card { border-radius: 14px; padding: 10px; color: #fff; min-height: 4.5rem; }
.melliflous-360 .d360-age-card strong { display: block; font-size: 1.2rem; }
.melliflous-360 .d360-age-card.is-green { background: #15803d; }
.melliflous-360 .d360-age-card.is-blue { background: #2563eb; }
.melliflous-360 .d360-age-card.is-amber { background: #d97706; }
.melliflous-360 .d360-age-card.is-red { background: #c8102e; }
.melliflous-360 .d360-empty { padding: 16px; border-radius: 16px; background: var(--card-bg, #fffaf3); }
.melliflous-360 .d360-rating { font-size: 2.4rem; font-weight: 800; }
.melliflous-360 .d360-rating.is-green { color: #15803d; }
.melliflous-360 .d360-rating.is-amber { color: #d97706; }
.melliflous-360 .d360-rating.is-red { color: #c8102e; }
.melliflous-360 .d360-details { display: grid; gap: 8px; margin: 0 0 12px; padding: 12px; border: 1px solid #ead9c8; border-radius: 16px; background: #fff; }
.melliflous-360 .d360-details h2 { margin: 0; font-size: 1rem; }
.melliflous-360 .d360-details p { margin: 0; overflow-wrap: anywhere; }
.melliflous-360 .d360-target-line { margin: 6px 0 0; font-weight: 650; }
@media (max-width: 720px) {
	.melliflous-360 .d360-strip, .melliflous-360 .d360-age, .melliflous-360 .d360-cards { grid-template-columns: 1fr; }
	.melliflous-360 .d360-stat-value { font-size: 1.8rem; }
}
.melliflous-360 .d360-filters-toggle {
	display: none;
	align-items: center;
	min-height: 44px;
	margin-top: 8px;
	padding: 0 14px;
	border: 1px solid #eadfd8;
	border-radius: 999px;
	background: #fff;
	color: #1c1917;
	font-weight: 700;
}
@media (max-width: 767.98px) {
	/* Phone, under 768: Distributor and Company stay on one compact row. */
	.melliflous-360 .toolbar {
		grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
		gap: 8px;
	}
	.melliflous-360 .toolbar .frappe-control { min-width: 0; }
	.melliflous-360 .d360-filters-toggle { display: inline-flex; }
	.melliflous-360:not(.is-filters-open) .d360-mode,
	.melliflous-360:not(.is-filters-open) .d360-pipe-filters { display: none; }
	.melliflous-360 { padding-bottom: var(--hisab-burger-clearance); }
}
`;

	function installStyles() {
		const id = "melliflous-distributor-360";
		try {
			if (window.frappe && frappe.dom && typeof frappe.dom.set_style === "function") {
				frappe.dom.set_style(PAGE_STYLE, id);
				return;
			}
		} catch (ignored) {
			/* a plain style tag below still applies the rules */
		}
		const parent = document.head || document.documentElement;
		if (!parent) return;
		let node = document.getElementById(id);
		if (!node) {
			node = document.createElement("style");
			node.id = id;
			parent.appendChild(node);
		}
		node.textContent = PAGE_STYLE;
	}

	installStyles();

	function el(tag, className, text) {
		const node = document.createElement(tag);
		if (className) node.className = className;
		if (text != null) node.textContent = text;
		return node;
	}

	function plain(text) {
		return String(text || "")
			.replace(/<[^>]*>/g, "")
			.trim();
	}

	function isRefused(error) {
		const status = Number(error && (error.status || error.statusCode));
		if (status === 403) return true;
		const payload = (error && (error.responseJSON || error)) || {};
		const blob = [payload.exc_type, payload.exception, payload._error_message, errorText(error)].join(" ");
		return /PermissionError|Not permitted|cannot open Distributor 360|do not have enough permissions/i.test(blob);
	}

	function errorText(error) {
		const payload = (error && (error.responseJSON || error)) || {};
		if (payload._server_messages) {
			try {
				const messages = JSON.parse(payload._server_messages);
				const first = JSON.parse(messages[0]);
				if (first && first.message) return plain(first.message);
			} catch (ignored) {
				/* use the fallback below */
			}
		}
		if (payload.exception) {
			const parts = String(payload.exception).split(":");
			const last = plain(parts[parts.length - 1]);
			if (last) return last;
		}
		if (payload.message) return plain(payload.message);
		if (error && error.message) return plain(error.message);
		return __("Something went wrong. Please try again.");
	}

	function contentHost(page, wrapper) {
		if (page && page.main && page.main[0]) return page.main[0];
		return (
			wrapper.querySelector(".layout-main-section") ||
			wrapper.querySelector(".page-content") ||
			wrapper
		);
	}

	function prettyDate(iso) {
		if (!iso) return "";
		const parts = String(iso).slice(0, 10).split("-");
		if (parts.length < 3) return String(iso);
		return `${Number(parts[2])} ${MONTHS[Number(parts[1]) - 1] || ""} ${parts[0]}`;
	}

	function moneyText(value, currency) {
		if (value == null || value === "") return "—";
		const number = Number(value);
		if (!Number.isFinite(number)) return "—";
		if (window.frappe && frappe.format) {
			try {
				return plain(frappe.format(number, { fieldtype: "Currency", options: currency || "" }));
			} catch (ignored) {
				/* fall through */
			}
		}
		const formatted = number.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
		return currency ? `${currency} ${formatted}` : formatted;
	}

	function docHref(doctype, name) {
		const slug = String(doctype || "")
			.toLowerCase()
			.replace(/ /g, "-");
		return `/desk/${slug}/${encodeURIComponent(name)}`;
	}

	function glyph(name) {
		const paths = {
			primary:
				'<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M4 19h16v2H4zm2-3 4-5 3 3 5-7 2 1.4-7 9.6-3-3-3 3.8z"/></svg>',
			secondary:
				'<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M4 7h16v2H4zm0 4h10v2H4zm0 4h16v2H4z"/></svg>',
			stock:
				'<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M3 7 12 3l9 4-9 4zm0 3.2V17l9 4 9-4v-6.8l-9 4z"/></svg>',
			billing:
				'<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M6 2h9l5 5v15H6zm8 1.5V8h4.5zM8 12h8v2H8zm0 4h6v2H8z"/></svg>',
			counters:
				'<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M4 18V6h4v12zm6 0V10h4v8zm6 0V4h4v14z"/></svg>',
			money:
				'<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 3a9 9 0 1 0 .01 18.01A9 9 0 0 0 12 3m1 14v1h-2v-1c-1.7-.3-3-1.4-3-3h2c0 .6.7 1 2 1s2-.4 2-1-1-1-2.5-1.3C8.2 12.1 7 11 7 9.2 7 7.4 8.4 6.2 11 6V5h2v1c1.5.2 2.6 1.1 2.9 2.5h-2c-.2-.5-.6-.8-1.4-.8-1 0-1.5.4-1.5 1s.6.9 2.2 1.2C15.8 10.4 17 11.5 17 13.3c0 1.9-1.5 3.2-4 3.7"/></svg>',
			visit:
				'<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a7 7 0 0 0-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 0 0-7-7m0 9.5A2.5 2.5 0 1 1 12 6a2.5 2.5 0 0 1 0 5.5"/></svg>',
			quote:
				'<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M6 4h9l5 5v11H6zm8 1.5V9h3.5zM8 13h8v2H8zm0 4h5v2H8z"/></svg>',
		};
		const node = el("span", "kpi-icon");
		node.innerHTML = paths[name] || "";
		const drawn = node.querySelector("svg");
		if (drawn) {
			drawn.setAttribute("width", "18");
			drawn.setAttribute("height", "18");
		}
		return node;
	}

	function render(page, wrapper) {
		installStyles();
		const host = contentHost(page, wrapper);
		const root = el("div", "melliflous-quick melliflous-360");
		host.replaceChildren(root);

		const note = el("div", "banner");
		note.hidden = true;
		root.appendChild(note);
		function show(message, isError) {
			note.hidden = false;
			note.classList.toggle("is-error", !!isError);
			note.textContent = message;
		}

		function showSectionError(error, fallback) {
			body.replaceChildren();
			if (isRefused(error)) {
				note.hidden = true;
				body.appendChild(el("p", "hint", __("Not available for your role")));
				return;
			}
			show(errorText(error), true);
			body.appendChild(el("p", "", __(fallback)));
		}

		const toolbar = el("div", "toolbar");
		const distributorSlot = el("div");
		const companySlot = el("div");
		distributorSlot.appendChild(el("label", "", __("Distributor")));
		companySlot.appendChild(el("label", "", __("Company")));
		toolbar.appendChild(distributorSlot);
		toolbar.appendChild(companySlot);
		root.appendChild(toolbar);

		const modeRow = el("div", "btn-row d360-mode");
		const allButton = pill(__("All distributors"), "stock", () => showAll());
		const oneButton = pill(__("This distributor"), "visit", () => showOne());
		const tasksButton = pill(__("Tasks"), "quote", () => showTasks());
		modeRow.appendChild(allButton);
		modeRow.appendChild(oneButton);
		modeRow.appendChild(tasksButton);
		const filtersToggle = el("button", "d360-filters-toggle", __("Filters"));
		filtersToggle.type = "button";
		filtersToggle.setAttribute("aria-expanded", "false");
		filtersToggle.addEventListener("click", () => {
			// Keep the current territory, month, and stage. The row stays in the page.
			const open = root.classList.toggle("is-filters-open");
			filtersToggle.setAttribute("aria-expanded", open ? "true" : "false");
		});
		root.appendChild(filtersToggle);
		root.appendChild(modeRow);

		const filters = {
			activity: "All",
			search: "",
			territory: "",
			account_manager: "",
			sales_person: "",
			rag: "",
			billing: "",
			division:
				(frappe.boot && frappe.boot.melliflous_branding && frappe.boot.melliflous_branding.division) || "",
			book: "",
		};
		const picked = new Set();
		let misPayload = null;
		let sortKey = "name";
		let sortDir = 1;
		let itemSortKey = "amount";
		let itemSortDir = -1;
		let viewMode = "all";
		let bookMode = false;
		let pipelineTerritory = "";
		let pipelineMonth = "";
		let pipelineStage = "";
		let pipelinePayload = null;
		let historyPreset = "12M";
		let historyTab = "billing";

		const filterBar = el("div", "mis-filters");
		filterBar.hidden = true;
		const activityRow = el("div", "btn-row");
		const activityButtons = {};
		["All", "Active", "Inactive", "No account manager"].forEach((label) => {
			const button = pill(__(label), "ghost", () => {
				filters.activity = label;
				paintActivity();
				schedule();
			});
			activityButtons[label] = button;
			activityRow.appendChild(button);
		});
		filterBar.appendChild(activityRow);
		const search = el("input", "form-control search-input");
		search.type = "search";
		search.placeholder = __("Search distributors");
		search.addEventListener("input", () => {
			filters.search = search.value;
			schedule();
		});
		filterBar.appendChild(search);
		const territorySlot = el("div", "filter-slot");
		const managerSlot = el("div", "filter-slot");
		const personSlot = el("div", "filter-slot");
		filterBar.appendChild(territorySlot);
		filterBar.appendChild(managerSlot);
		filterBar.appendChild(personSlot);
		const rag = el("select", "form-control");
		[
			["", __("Any achievement")],
			["green", __("Green, 90% or more")],
			["amber", __("Amber, 60–89%")],
			["red", __("Red, under 60%")],
		].forEach((option) => {
			const node = el("option", "", option[1]);
			node.value = option[0];
			rag.appendChild(node);
		});
		rag.addEventListener("change", () => {
			filters.rag = rag.value;
			schedule();
		});
		filterBar.appendChild(rag);
		const billing = el("select", "form-control");
		[
			["", __("Any billing status")],
			["Active", __("Billing active")],
			["Blocked", __("Blocked")],
			["Blacklisted", __("Blacklisted")],
		].forEach((option) => {
			const node = el("option", "", option[1]);
			node.value = option[0];
			billing.appendChild(node);
		});
		billing.addEventListener("change", () => {
			filters.billing = billing.value;
			schedule();
		});
		filterBar.appendChild(billing);
		const divisionFilter = el("select", "form-control");
		const divisionBlank = el("option", "", __("All divisions"));
		divisionBlank.value = "";
		divisionFilter.appendChild(divisionBlank);
		const bootDivisions =
			(frappe.boot && frappe.boot.melliflous_branding && frappe.boot.melliflous_branding.divisions) || [];
		const bootCompany = (frappe.boot && frappe.boot.melliflous_branding && frappe.boot.melliflous_branding.company) || "";
		bootDivisions
			.filter((row) => !bootCompany || row.company === bootCompany)
			.forEach((row) => {
				const option = el("option", "", row.division_name || row.name);
				option.value = row.name;
				divisionFilter.appendChild(option);
			});
		divisionFilter.value = filters.division;
		divisionFilter.addEventListener("change", () => {
			filters.division = divisionFilter.value;
			schedule();
		});
		filterBar.appendChild(divisionFilter);
		filterBar.appendChild(
			pill(__("Export Excel / CSV"), "quote", () => exportDistributors(misPayload))
		);
		const bulkButton = pill(__("Apply recommended to selected"), "target bulk-apply", () => applyRecommended());
		filterBar.appendChild(bulkButton);
		root.appendChild(filterBar);
		function paintActivity() {
			Object.keys(activityButtons).forEach((label) => {
				activityButtons[label].classList.toggle("is-on", filters.activity === label);
			});
		}
		paintActivity();

		let distributorControl;
		let companyControl;
		try {
			distributorControl = frappe.ui.form.make_control({
				parent: distributorSlot,
				df: {
					fieldtype: "Link",
					options: "Customer",
					fieldname: "distributor",
					label: __("Distributor"),
					ignore_user_permissions: 1,
					get_query() {
						return {
							query: "melliflous_branding.distributor_records.distributor_link_query",
							filters: {
								company: (companyControl && companyControl.get_value && companyControl.get_value()) || "",
								division: filters.division || "",
							},
						};
					},
					change() {
						schedule();
					},
				},
				render_input: true,
			});
			companyControl = frappe.ui.form.make_control({
				parent: companySlot,
				df: {
					fieldtype: "Link",
					options: "Company",
					fieldname: "company",
					label: __("Company"),
					ignore_user_permissions: 1,
					change() {
						schedule();
					},
				},
				render_input: true,
			});
			distributorControl.refresh();
			companyControl.refresh();
			const territoryControl = frappe.ui.form.make_control({
				parent: territorySlot,
				df: {
					fieldtype: "Link",
					options: "Territory",
					fieldname: "territory",
					label: __("Territory"),
					change() {
						filters.territory = territoryControl.get_value() || "";
						schedule();
					},
				},
				render_input: true,
			});
			const managerControl = frappe.ui.form.make_control({
				parent: managerSlot,
				df: {
					fieldtype: "Link",
					options: "User",
					fieldname: "account_manager",
					label: __("Salesman / account manager"),
					change() {
						filters.account_manager = managerControl.get_value() || "";
						schedule();
					},
				},
				render_input: true,
			});
			const personControl = frappe.ui.form.make_control({
				parent: personSlot,
				df: {
					fieldtype: "Link",
					options: "Sales Person",
					fieldname: "sales_person",
					label: __("Sales Person"),
					change() {
						filters.sales_person = personControl.get_value() || "";
						schedule();
					},
				},
				render_input: true,
			});
			territoryControl.refresh();
			managerControl.refresh();
			personControl.refresh();
		} catch (error) {
			show(errorText(error), true);
			root.appendChild(el("p", "", __("The distributor page could not be built.")));
			return;
		}

		const actions = el("div", "btn-row");
		if (window.melliflousInvoicingToolsOn && window.melliflousInvoicingToolsOn()) {
			actions.appendChild(pill(__("New Invoice"), "target", openInvoice));
		}
		if (canReceivePayment()) {
			actions.appendChild(pill(__("Receive payment"), "visit", () => openPayment()));
		}
		actions.appendChild(pill(__("New Visit"), "visit", () => openNew("Distributor Visit", { visit_date: frappe.datetime.get_today() })));
		actions.appendChild(pill(__("New Quotation"), "quote", openQuotation));
		actions.appendChild(
			pill(__("New Complaint"), "complaint", () =>
				openNew("Distributor Complaint", { complaint_date: frappe.datetime.get_today() })
			)
		);
		actions.appendChild(pill(__("Set Target"), "target", () => openSetTarget(state)));
		actions.appendChild(
			pill(__("New Gift/Incentive"), "quote", () =>
				openNew("Distributor Benefit", { benefit_date: frappe.datetime.get_today() })
			)
		);
		root.appendChild(actions);

		const growthRow = el("div", "growth-row");
		const growthLabel = el("label", "", __("Growth % for the next target"));
		const growth = el("input", "form-control");
		growth.type = "number";
		growth.min = "-50";
		growth.max = "200";
		growth.step = "1";
		growth.value = "10";
		growthRow.appendChild(growthLabel);
		growthRow.appendChild(growth);
		growthRow.hidden = true;
		root.appendChild(growthRow);

		const body = el("div");
		root.appendChild(body);

		let requestId = 0;
		let recordHost = null;
		let state = null;
		let timer = 0;
		let silence = false;

		function selectedDistributor() {
			return (distributorControl.get_value && distributorControl.get_value()) || "";
		}

		function selectedCompany() {
			return (companyControl.get_value && companyControl.get_value()) || "";
		}

		function monthStart() {
			const now = new Date();
			const month = String(now.getMonth() + 1).padStart(2, "0");
			return now.getFullYear() + "-" + month + "-01";
		}

		function todayText() {
			if (frappe.datetime && frappe.datetime.get_today) return frappe.datetime.get_today();
			const now = new Date();
			const month = String(now.getMonth() + 1).padStart(2, "0");
			const day = String(now.getDate()).padStart(2, "0");
			return now.getFullYear() + "-" + month + "-" + day;
		}

		function openForm(doctype, name) {
			if (!doctype || !name || !frappe.set_route) return;
			if (window.melliflousOpenDoc) window.melliflousOpenDoc(doctype, name);
			else frappe.set_route("Form", doctype, name);
		}

		function openNew(doctype, values) {
			frappe.route_options = values || {};
			frappe.new_doc(doctype);
		}

		function openList(doctype, filters) {
			const options = {};
			Object.keys(filters || {}).forEach((key) => {
				const value = filters[key];
				if (value != null && value !== "") options[key] = value;
			});
			frappe.route_options = options;
			frappe.set_route("List", doctype);
		}

		function profileNames(list) {
			const names = (list || []).filter(Boolean);
			return names.length ? names : ["__none__"];
		}

		function openEmployee(name) {
			if (!name) return;
			frappe.route_options = { person: name };
			frappe.set_route("employee-activity");
		}

		function schedule() {
			if (silence) return;
			window.clearTimeout(timer);
			timer = window.setTimeout(load, 200);
		}

		function sameView(customer) {
			if (viewMode !== "one") return false;
			if (!state || state.customer !== customer) return false;
			const shown = state.history && state.history.preset;
			return (state.company || "") === selectedCompany() && shown === historyPreset;
		}

		function paintChrome() {
			const all = viewMode === "all";
			const tasks = viewMode === "tasks";
			filterBar.hidden = tasks || !all || !bookMode;
			actions.hidden = tasks || all;
			allButton.classList.toggle("is-on", all && !tasks);
			oneButton.classList.toggle("is-on", viewMode === "one");
			tasksButton.classList.toggle("is-on", tasks);
			bulkButton.hidden = !canSetTargets();
		}

		function showAll() {
			viewMode = "all";
			bookMode = false;
			rememberView("all");
			silence = true;
			if (distributorControl.set_value) distributorControl.set_value("");
			window.setTimeout(() => {
				silence = false;
				loadPipeline();
			}, 0);
		}

		function showOne() {
			viewMode = "one";
			rememberView("");
			if (!selectedDistributor()) {
				paintChrome();
				body.replaceChildren();
				body.appendChild(el("p", "hint", __("Pick a distributor.")));
				return;
			}
			load();
		}

		const taskFilters = { assignee: "", priority: "", status: "", distributor: "", van: "" };

		function canCreateTask() {
			return !!(frappe.model && frappe.model.can_create && frappe.model.can_create("Field Task"));
		}

		function showTasks(preset) {
			viewMode = "tasks";
			if (preset && preset.distributor != null) taskFilters.distributor = preset.distributor;
			if (preset && preset.van != null) taskFilters.van = preset.van;
			paintChrome();
			loadTaskBoard();
		}

		function loadTaskBoard() {
			const current = ++requestId;
			body.replaceChildren();
			body.appendChild(el("p", "", __("Loading…")));
			frappe
				.call({ method: "melliflous_branding.field_task_records.task_board", args: taskFilters })
				.then((response) => {
					if (current !== requestId) return;
					drawTaskBoard(response.message || {});
				})
				.catch((error) => {
					if (current !== requestId) return;
					body.replaceChildren();
					show(errorText(error), true);
				});
		}

		function drawTaskBoard(data) {
			body.replaceChildren();
			const summary = data.summary || {};
			const counts = el("div", "btn-row");
			[
				[__("Open"), summary.open],
				[__("In progress"), summary.in_progress],
				[__("Done"), summary.done],
				[__("Overdue"), summary.overdue],
				[__("{0}% complete", [String(summary.completion || 0)]), null],
			].forEach((pair) => {
				const label = pair[1] == null ? pair[0] : pair[0] + " " + pair[1];
				counts.appendChild(el("span", "qpill", label));
			});
			body.appendChild(counts);
			body.appendChild(taskFilterRow());
			if (canCreateTask()) {
				body.appendChild(pill(__("+ New Task"), "target", () => openTaskDialog({})));
			}
			const tasks = data.tasks || [];
			if (!tasks.length) {
				body.appendChild(el("p", "hint", __("No tasks match these filters.")));
				return;
			}
			tasks.forEach((task) => body.appendChild(taskCard(task)));
		}

		function taskFilterRow() {
			const row = el("div", "pipe-filters");
			const assignee = el("input", "form-control");
			assignee.placeholder = __("Assignee");
			assignee.value = taskFilters.assignee;
			assignee.addEventListener("change", () => {
				taskFilters.assignee = assignee.value;
				loadTaskBoard();
			});
			row.appendChild(assignee);
			row.appendChild(
				taskSelect("priority", __("Any priority"), ["Low", "Medium", "High", "Urgent"])
			);
			row.appendChild(
				taskSelect("status", __("Any status"), ["Open", "In Progress", "Done", "Cancelled"])
			);
			const distributor = el("input", "form-control");
			distributor.placeholder = __("Distributor");
			distributor.value = taskFilters.distributor;
			distributor.addEventListener("change", () => {
				taskFilters.distributor = distributor.value;
				loadTaskBoard();
			});
			const van = el("input", "form-control");
			van.placeholder = __("Van");
			van.value = taskFilters.van;
			van.addEventListener("change", () => {
				taskFilters.van = van.value;
				loadTaskBoard();
			});
			row.appendChild(distributor);
			row.appendChild(van);
			return row;
		}

		function taskSelect(key, blank, options) {
			const select = el("select", "form-control");
			select.appendChild(optionNode("", blank));
			options.forEach((name) => select.appendChild(optionNode(name, __(name))));
			select.value = taskFilters[key] || "";
			select.addEventListener("change", () => {
				taskFilters[key] = select.value;
				loadTaskBoard();
			});
			return select;
		}

		function taskCard(task) {
			const card = el("article", "pipe-card");
			if (task.overdue) card.style.outline = "1px solid #dc2626";
			const title = el("a", "pipe-name", task.title || task.name);
			title.href = "#";
			title.addEventListener("click", (event) => {
				event.preventDefault();
				openTaskUpdate(task);
			});
			card.appendChild(title);
			const bits = [
				task.assigned_to_name || task.assigned_to,
				task.priority,
				task.status,
				task.due_date,
				task.distributor,
				task.van,
			];
			if (task.overdue) bits.push(__("Overdue"));
			card.appendChild(el("div", "pipe-meta", bits.filter(Boolean).join(" · ")));
			card.appendChild(progress(task.progress, task.overdue ? "red" : "green"));
			card.appendChild(el("div", "pipe-target-pct", String(task.progress || 0) + "%"));
			return card;
		}

		function openTaskDialog(seed) {
			if (!frappe.ui || !frappe.ui.Dialog) return;
			const dialog = new frappe.ui.Dialog({
				title: __("New Task"),
				fields: [
					{ fieldname: "title", fieldtype: "Data", label: __("Title"), reqd: 1 },
					{ fieldname: "description", fieldtype: "Small Text", label: __("Description") },
					{ fieldname: "assigned_to", fieldtype: "Link", options: "User", label: __("Assign to"), reqd: 1 },
					{
						fieldname: "priority",
						fieldtype: "Select",
						options: "Low\nMedium\nHigh\nUrgent",
						default: "Medium",
						label: __("Priority"),
					},
					{ fieldname: "due_date", fieldtype: "Date", label: __("Due date") },
					{
						fieldname: "distributor",
						fieldtype: "Link",
						options: "Customer",
						label: __("Distributor"),
						default: (seed && seed.distributor) || taskFilters.distributor || "",
					},
					{
						fieldname: "van",
						fieldtype: "Link",
						options: "Van",
						label: __("Van"),
						default: (seed && seed.van) || "",
					},
					{
						fieldname: "company",
						fieldtype: "Link",
						options: "Company",
						label: __("Company"),
						default: selectedCompany() || "",
					},
				],
				primary_action_label: __("Save"),
				primary_action(values) {
					frappe.call({
						method: "melliflous_branding.field_task_records.create_task",
						args: values,
						callback() {
							dialog.hide();
							loadTaskBoard();
						},
					});
				},
			});
			dialog.show();
		}

		function openTaskUpdate(task) {
			if (!frappe.ui || !frappe.ui.Dialog) {
				frappe.set_route("Form", "Field Task", task.name);
				return;
			}
			const dialog = new frappe.ui.Dialog({
				title: task.title || __("Task"),
				fields: [
					{
						fieldname: "status",
						fieldtype: "Select",
						options: "Open\nIn Progress\nDone\nCancelled",
						default: task.status,
						label: __("Status"),
					},
					{
						fieldname: "progress",
						fieldtype: "Int",
						label: __("Progress %"),
						default: task.progress || 0,
					},
					{ fieldname: "note", fieldtype: "Small Text", label: __("Progress note") },
				],
				primary_action_label: __("Update"),
				primary_action(values) {
					frappe.call({
						method: "melliflous_branding.field_task_records.update_task",
						args: { name: task.name, status: values.status, progress: values.progress, note: values.note },
						callback() {
							dialog.hide();
							loadTaskBoard();
						},
					});
				},
			});
			dialog.show();
		}

		function refreshTaskBadges() {
			const cards = body.querySelectorAll("[data-task-distributor]");
			if (!cards.length) return;
			const names = Array.from(cards)
				.map((node) => node.getAttribute("data-task-distributor"))
				.filter(Boolean);
			frappe.call({
				method: "melliflous_branding.field_task_records.open_counts",
				args: { distributors: names },
				callback(response) {
					const counts = (response && response.message && response.message.distributors) || {};
					cards.forEach((node) => {
						const name = node.getAttribute("data-task-distributor");
						const count = Number(counts[name] || 0);
						let badge = node.querySelector(".task-count");
						if (!badge) {
							badge = el("button", "task-count", "");
							badge.type = "button";
							badge.addEventListener("click", (event) => {
								event.stopPropagation();
								showTasks({ distributor: name });
							});
							node.appendChild(badge);
						}
						badge.textContent = count ? __("{0} open tasks", [String(count)]) : __("No open tasks");
					});
				},
			});
		}

		function pageQuery() {
			const search = new URLSearchParams(window.location.search || "");
			if (search.get("view")) return search;
			const hash = window.location.hash || "";
			const query = hash.includes("?") ? hash.slice(hash.indexOf("?")) : "";
			return new URLSearchParams(query);
		}

		function rememberView(view) {
			try {
				const url = new URL(window.location.href);
				if (view) url.searchParams.set("view", view);
				else url.searchParams.delete("view");
				window.history.replaceState(null, "", `${url.pathname}${url.search}`);
			} catch (ignored) {
				/* the page still switches without rewriting the address */
			}
		}

		function load() {
			const customer = selectedDistributor();
			if (!customer) {
				if (bookMode) loadAll();
				else loadPipeline();
				return;
			}
			viewMode = "one";
			paintChrome();
			body.replaceChildren();
			if (sameView(customer)) {
				draw(state);
				return;
			}
			const current = ++requestId;
			body.appendChild(el("p", "", __("Loading…")));
			note.hidden = true;
			frappe.call({
				method: `${API}.dashboard`,
				args: {
					customer: customer,
					company: selectedCompany(),
					growth_pct: growth.value,
					history_preset: historyPreset,
				},
				silent: true,
				error() {},
			}).then(
				(response) => {
					if (current !== requestId) return;
					state = response.message || {};
					if (state.company && selectedCompany() !== state.company) {
						silence = true;
						companyControl.set_value(state.company);
						window.setTimeout(() => {
							silence = false;
						}, 800);
					}
					draw(state);
				},
				(error) => {
					if (current !== requestId) return;
					showSectionError(error, "The distributor could not be loaded.");
				}
			);
		}

		function pill(label, tone, onClick) {
			const button = el("button", `pill ${tone}`, label);
			button.type = "button";
			button.addEventListener("click", onClick);
			return button;
		}

		function openNew(doctype, values) {
			const customer = selectedDistributor();
			if (!customer) {
				show(__("Pick a distributor first."), true);
				return;
			}
			frappe.route_options = Object.assign(
				{ distributor: customer, company: selectedCompany() || (state && state.company) },
				values
			);
			frappe.new_doc(doctype);
		}

		function openInvoice() {
			const customer = selectedDistributor();
			if (!customer) {
				show(__("Pick a distributor first."), true);
				return;
			}
			frappe.route_options = {
				customer: customer,
				company: selectedCompany() || (state && state.company) || "",
			};
			frappe.set_route("bulk-invoice");
		}

		function openKhata(customer) {
			if (!customer || !frappe.set_route) return;
			frappe.route_options = {
				party: customer,
				party_type: "Customer",
				company: selectedCompany() || (state && state.company) || "",
			};
			frappe.set_route("parties-khata");
		}

		function openPayment(card) {
			const customer =
				(card && card.customer) || (state && state.customer) || selectedDistributor();
			const company = (card && card.company) || (state && state.company) || selectedCompany();
			if (!customer) {
				show(__("Pick a distributor first."), true);
				return;
			}
			if (!window.melliflousReceivePayment) return;
			window.melliflousReceivePayment({
				customer: customer,
				company: company || "",
				posting_date: todayText(),
				onSaved() {
					load();
				},
			});
		}

		function openQuotation() {
			const customer = selectedDistributor();
			if (!customer) {
				show(__("Pick a distributor first."), true);
				return;
			}
			frappe.route_options = {
				quotation_to: "Customer",
				party_name: customer,
				company: selectedCompany() || (state && state.company) || "",
			};
			frappe.new_doc("Quotation");
		}

		const HOME_AREAS = [
			["overview", "Overview", "⌂"],
			["orders", "Orders & Dispatch", "→"],
			["targets", "Targets", "◎"],
			["ledger", "Ledger & Collections", "₹"],
			["stock", "Stock", "▤"],
			["schemes", "Schemes & Claims", "%"],
			["beats", "Beats & Retailers", "⌖"],
			["visits", "Visits", "✓"],
			["tasks", "Tasks", "☐"],
			["complaints", "Complaints", "!"],
			["documents", "Documents", "▦"],
			["scorecard", "Scorecard", "★"],
		];
		const HOME_ACTION = {
			orders: ["New Order", "order"],
			targets: ["Set target", "target"],
			ledger: ["Log collection", "follow_up"],
			stock: ["New statement", "statement"],
			schemes: ["New claim", "claim"],
			beats: ["New beat", "beat"],
			visits: ["New visit", "visit"],
			tasks: ["New task", "task"],
			complaints: ["New complaint", "complaint"],
			documents: ["Edit documents", "documents"],
		};

		function draw(data) {
			body.replaceChildren();
			const home = el("section", "d360-home");
			const overview = el("div", "d360-overview");
			body.appendChild(home);
			body.appendChild(overview);
			if (data.details) body.insertBefore(detailsSection(data), home);
			paintDistributorHome(home, overview, data);
			const currency = data.currency || "";
			const signals = data.signals || {};
			const profile = data.profile;
			overview.appendChild(headerBand(data, profile));
			overview.appendChild(el("h2", "", __("Order timeline")));
			overview.appendChild(orderTimeline(data.order_timeline || []));
			overview.appendChild(documentsPanel(data));
			overview.appendChild(historyPanel(data.history || {}, currency));
			overview.appendChild(kpiRow(data, signals, currency));
			overview.appendChild(quotationPanel(data, currency));
			overview.appendChild(draftPanel((data.tabs || {}).draft_invoices || [], currency));
			overview.appendChild(targetCard(data, signals, currency));
			overview.appendChild(el("h2", "", __("Top products")));
			overview.appendChild(products(data.products || [], currency));
			overview.appendChild(el("h2", "", __("Product mix")));
			overview.appendChild(mix(data.mix || {}));
			overview.appendChild(el("h2", "", __("Timeline")));
			overview.appendChild(timeline(data.tabs || {}, currency));
			overview.appendChild(el("h2", "", __("Buying pattern")));
			overview.appendChild(buyingCards(data.buying || {}, currency));
			overview.appendChild(el("h2", "", __("Primary and secondary")));
			overview.appendChild(chart(data.chart || []));
			overview.appendChild(el("h2", "", __("Records")));
			recordHost = overview;
			drawTabs(data.tabs || {}, currency);
			recordHost = null;
			overview.appendChild(legend());
		}

		function homeMemory(area, value) {
			const key = "melliflous-d360-home-filter";
			let saved = {};
			try {
				saved = JSON.parse(window.localStorage.getItem(key) || "{}");
			} catch (error) {
				saved = {};
			}
			if (value === undefined) return saved[area] || "";
			saved[area] = value;
			window.localStorage.setItem(key, JSON.stringify(saved));
			return value;
		}

		function toneFor(status) {
			const text = String(status || "").toLowerCase();
			if (!text) return "blue";
			if (/(draft|closed|inactive|cancelled)/.test(text)) return "grey";
			if (/(overdue|reject|crossed|not achieved|^c$|missed|unpaid)/.test(text)) return "red";
			if (/(due soon|at risk|^b$|partial|in progress)/.test(text)) return "amber";
			if (/(paid|done|achieved|approved|settled|kept|^a$|within)/.test(text)) return "green";
			return "blue";
		}

		function statusPill(status) {
			return el("span", "d360-pill is-" + toneFor(status), status || __("Open"));
		}

		function paintDistributorHome(home, overview, data) {
			home.replaceChildren();
			home.appendChild(el("p", "d360-loading", __("Loading the distributor home…")));
			frappe.call({
				method: "melliflous_branding.distributor_home_records.distributor_home",
				args: { customer: data.customer, company: data.company || "" },
				callback(response) {
					renderHome(home, overview, data, (response && response.message) || {});
				},
				error() {
					home.replaceChildren();
					home.appendChild(el("p", "d360-empty", __("The summary could not be loaded. The distributor page below is unchanged.")));
				},
			});
		}

		function renderHome(home, overview, data, payload) {
			home.replaceChildren();
			const summary = payload.summary || {};
			const strip = el("div", "d360-strip");
			[
				[__("MTD target"), moneyText(summary.target, data.currency), "blue", String(summary.percent || 0) + "% achieved"],
				[__("Achieved"), moneyText(summary.achieved, data.currency), Number(summary.percent) >= 100 ? "green" : "amber", String(summary.percent || 0) + "% achieved"],
				[__("Outstanding"), moneyText(summary.outstanding, data.currency), "blue"],
				[__("Overdue"), moneyText(summary.overdue, data.currency), Number(summary.overdue) > 0 ? "red" : "green"],
				[__("Credit"), summary.credit_status || __("No limit"), summary.credit_crossed ? "red" : "green"],
				[__("Rating"), summary.rating || "—", summary.rating === "A" ? "green" : summary.rating === "B" ? "amber" : summary.rating === "C" ? "red" : "grey"],
				[__("Open tasks"), String(summary.open_tasks || 0), "blue"],
				[__("Complaints"), String(summary.open_complaints || 0), Number(summary.open_complaints) ? "amber" : "green"],
				[__("Claims"), String(summary.open_claims || 0), "blue"],
			].forEach((card, index) => {
				const node = el("article", "d360-stat is-clickable is-" + card[2]);
				node.appendChild(el("span", "d360-stat-label", card[0]));
				node.appendChild(el("strong", "d360-stat-value", card[1]));
				if (card[3]) node.appendChild(el("span", "d360-stat-note", card[3]));
				node.addEventListener("click", () => openSummary(index, data));
				strip.appendChild(node);
			});
			home.appendChild(strip);
			if (summary.credit_crossed) {
				home.appendChild(el("p", "d360-banner is-red", __("Outstanding is over the customer credit limit.")));
			}
			const bar = el("div", "d360-tabs");
			const panel = el("div", "d360-panel");
			home.appendChild(bar);
			home.appendChild(panel);
			let current = homeMemory("tab") || "overview";
			if (!HOME_AREAS.some((row) => row[0] === current)) current = "overview";
			function show(area) {
				current = homeMemory("tab", area);
				Array.from(bar.children).forEach((button) => button.classList.toggle("is-on", button.dataset.area === area));
				overview.hidden = area !== "overview";
				panel.hidden = area === "overview";
				if (area !== "overview") renderArea(panel, area, payload, data);
			}
			HOME_AREAS.forEach((row) => {
				const button = el("button", "d360-tab", row[2] + " " + __(row[1]));
				button.type = "button";
				button.dataset.area = row[0];
				button.addEventListener("click", () => show(row[0]));
				bar.appendChild(button);
			});
			show(current);
		}

		function renderArea(panel, area, payload, data) {
			panel.replaceChildren();
			const spec = HOME_AREAS.find((row) => row[0] === area) || HOME_AREAS[0];
			const head = el("div", "d360-head");
			head.appendChild(el("span", "d360-icon", spec[2]));
			head.appendChild(el("h2", "", __(spec[1])));
			panel.appendChild(head);
			const action = HOME_ACTION[area];
			if (action) {
				panel.appendChild(pill(__(action[0]), "target d360-primary", () => runHomeAction(action[1], data, payload)));
			}
			if (area === "targets") panel.appendChild(targetBlock(payload, data));
			if (area === "targets") {
				(payload.targets || []).forEach((row) => {
					const card = el("article", "d360-card");
					card.appendChild(el("strong", "", row.title || row.name || ""));
					card.appendChild(el("p", "d360-target-line", __("{0} of {1} · {2}% achieved", [
						moneyText(row.achieved, data.currency),
						moneyText(row.target_amount, data.currency),
						String(row.achievement_pct == null ? 0 : row.achievement_pct),
					])));
					if (canSetTargets()) {
						card.appendChild(pill(__("Edit"), "ghost", () => openSetTarget({
							customer: data.customer,
							company: data.company,
							target: row.target_amount,
							target_source: row.status,
							target_month: row.from_date,
						})));
					}
					panel.appendChild(card);
				});
				return;
			}
			if (area === "ledger") {
				panel.appendChild(ageingBlocks(payload.ageing || {}));
				const entries = payload.ledger || [];
				if (!entries.length) panel.appendChild(el("p", "d360-empty", __("No ledger entries or outstanding invoices for this distributor.")));
				entries.forEach((row) => panel.appendChild(homeCard(row)));
				return;
			}
			if (area === "scorecard") {
				panel.appendChild(scoreBlock(payload.scorecard || {}));
				return;
			}
			if (area === "documents") {
				panel.appendChild(documentBlock(payload.documents || {}, data));
				return;
			}
			let rows = Array.isArray(payload[area]) ? payload[area] : [];
			if (area === "schemes") rows = (payload.schemes || []).concat(payload.claims || []);
			const filter = el("input", "form-control d360-filter");
			filter.placeholder = __("Filter this list");
			filter.value = homeMemory(area);
			const list = el("div", "d360-cards");
			function paint() {
				const query = filter.value.trim().toLowerCase();
				list.replaceChildren();
				const shown = rows.filter((row) => !query || JSON.stringify(row).toLowerCase().indexOf(query) !== -1);
				if (!shown.length) {
					const empty = el("div", "d360-empty");
					empty.appendChild(el("p", "", __("Nothing here yet.")));
					if (action) empty.appendChild(pill(__(action[0]), "target", () => runHomeAction(action[1], data, payload)));
					list.appendChild(empty);
					return;
				}
				shown.forEach((row) => list.appendChild(homeCard(row)));
			}
			filter.addEventListener("input", () => {
				homeMemory(area, filter.value);
				paint();
			});
			if (rows.length || area !== "scorecard") panel.appendChild(filter);
			panel.appendChild(list);
			paint();
		}

		function openSummary(index, data) {
			const customer = data.customer;
			const company = data.company || selectedCompany();
			const month = [monthStart(), todayText()];
			if (index === 0) {
				openList("Customer Primary Target", { customer, company, period_type: "Monthly", from_date: monthStart() });
			} else if (index === 1) {
				openList("Sales Invoice", { customer, company, docstatus: 1, posting_date: ["Between", month] });
			} else if (index === 2 || index === 3) {
				openDistributorLedger(data, index === 3);
			} else if (index === 4 || index === 5) {
				openForm("Customer", customer);
			} else if (index === 6) {
				openList("Field Task", { distributor: customer, status: ["in", ["Open", "In Progress"]] });
			} else if (index === 7) {
				openList("Distributor Complaint", { distributor: customer });
			} else if (index === 8) {
				openList("Scheme Claim", { distributor: customer });
			}
		}

		function homeCard(row) {
			const card = el("article", "d360-card is-clickable");
			const title = el("button", "d360-card-title", row.title || row.name || __("Open"));
			title.type = "button";
			const open = () => {
				if (row.doctype && row.name) openForm(row.doctype, row.name);
				else if (row.name && row.van) openForm("Van Beat", row.name);
				else if (row.file) window.open(row.file, "_blank");
			};
			title.addEventListener("click", (event) => {
				event.stopPropagation();
				open();
			});
			card.addEventListener("click", open);
			card.appendChild(title);
			if (row.status) card.appendChild(statusPill(row.status));
			const bits = [row.date, row.detail, row.van, row.weekday].filter((bit) => bit != null && bit !== "");
			if (bits.length) card.appendChild(el("p", "d360-meta", bits.join(" · ")));
			if (row.percent != null) {
				const track = el("div", "d360-track");
				const fill = el("span", "d360-fill is-" + (row.tone && row.tone !== "neutral" ? row.tone : "grey"));
				fill.style.width = Math.max(0, Math.min(100, Number(row.percent) || 0)) + "%";
				track.appendChild(fill);
				card.appendChild(track);
			}
			if (row.retailers != null) {
				card.appendChild(el("p", "", __("{0} retailers · {1} visited · {2} not visited", [String(row.retailers), String(row.visited || 0), String(row.not_visited || 0)])));
			}
			return card;
		}

		function openDistributorLedger(data, overdueOnly) {
			const customer = data && data.customer;
			const company = (data && data.company) || selectedCompany();
			if (!customer) return;
			homeMemory("tab", "ledger");
			const home = body.querySelector(".d360-home");
			const ledgerTab = home && home.querySelector('.d360-tab[data-area="ledger"]');
			if (ledgerTab) ledgerTab.click();
			const panel = home && home.querySelector(".d360-panel");
			if (panel && overdueOnly) {
				panel.querySelectorAll(".d360-card").forEach((card) => {
					card.hidden = (card.textContent || "").indexOf("Outstanding") === -1 && (card.textContent || "").indexOf("Overdue") === -1;
				});
			}
		}

		function addressLines(text) {
			return String(text || "")
				.split(/<br\s*\/?>/i)
				.map((part) => part.trim())
				.filter(Boolean);
		}

		function detailsSection(data) {
			const details = data.details || {};
			const box = el("section", "d360-details");
			box.appendChild(el("h2", "", __("Distributor details")));
			(details.addresses || []).forEach((row) => {
				const line = el("p", "");
				line.appendChild(document.createTextNode((row.kind || __("Address")) + ": "));
				addressLines(row.text).forEach((part, index) => {
					if (index) line.appendChild(document.createElement("br"));
					line.appendChild(document.createTextNode(part));
				});
				box.appendChild(line);
			});
			if (!(details.addresses || []).length) box.appendChild(el("p", "", __("No address on file.")));
			(details.contacts || []).forEach((row) => {
				box.appendChild(el("p", "", [row.name, row.mobile, row.email].filter(Boolean).join(" · ")));
			});
			if (!(details.contacts || []).length) box.appendChild(el("p", "", __("No contact on file.")));
			const vans = details.vans || [];
			if (!vans.length) box.appendChild(el("p", "", __("Vans") + ": " + __("None")));
			vans.forEach((van) => {
				const team = (van.team || []).join(", ");
				box.appendChild(el("p", "", [van.name, van.status, van.dedicated_sr ? __("SR") + " " + van.dedicated_sr : "", team ? __("Team") + " " + team : ""].filter(Boolean).join(" · ")));
			});
			box.appendChild(el("p", "", __("Beats") + ": " + ((details.beats || []).join(", ") || __("None"))));
			(details.people || []).forEach((row) => {
				box.appendChild(el("p", "", (row.role || "") + ": " + (row.name || "")));
			});
			if (!(details.people || []).length) box.appendChild(el("p", "", __("No salesperson linked.")));
			return box;
		}

		function targetBlock(payload, data) {
			const summary = payload.summary || {};
			const wrap = el("div", "d360-progress");
			wrap.appendChild(el("p", "d360-target-line", __("{0} of {1} · {2}% achieved", [moneyText(summary.achieved, data.currency), moneyText(summary.target, data.currency), String(summary.percent || 0)])));
			const track = el("div", "d360-track");
			const fill = el("span", "d360-fill is-" + (summary.target_tone && summary.target_tone !== "neutral" ? summary.target_tone : "grey"));
			fill.style.width = Math.max(0, Math.min(100, Number(summary.percent) || 0)) + "%";
			track.appendChild(fill);
			wrap.appendChild(track);
			return wrap;
		}

		function ageingBlocks(aged) {
			const row = el("div", "d360-age");
			[
				["0–30", aged["0_30"], "green"],
				["31–60", aged["31_60"], "blue"],
				["61–90", aged["61_90"], "amber"],
				["90+", aged["90_plus"], "red"],
			].forEach((bucket) => {
				const node = el("article", "d360-age-card is-" + bucket[2]);
				node.appendChild(el("span", "", bucket[0]));
				node.appendChild(el("strong", "", moneyText(bucket[1])));
				row.appendChild(node);
			});
			return row;
		}

		function scoreBlock(score) {
			const wrap = el("div", "d360-score");
			wrap.appendChild(el("p", "d360-rating is-" + toneFor(score.rating || ""), score.rating || __("Not enough history yet")));
			wrap.appendChild(el("p", "", __("Growth {0}% · pays in {1} days · stock turns {2}", [String(score.growth ?? "—"), String(score.pay_days ?? "—"), String(score.rotation ?? "—")])));
			return wrap;
		}

		function documentBlock(profile, data) {
			const wrap = el("div", "d360-docs");
			const lines = [
				[__("Firm"), profile.firm_name],
				[__("GST"), profile.gstin],
				[__("FSSAI"), profile.fssai],
				[__("PAN"), profile.pan],
				[__("Bank"), [profile.bank_name, profile.bank_account, profile.ifsc].filter(Boolean).join(" · ")],
				[__("Cheque"), [profile.security_cheque_no, profile.security_cheque_bank, profile.security_cheque_returned ? __("Returned") : ""].filter(Boolean).join(" · ")],
				[__("Exit"), [profile.exit_date, profile.exit_reason].filter(Boolean).join(" · ")],
			];
			lines.forEach((line) => {
				const row = el("button", "d360-card-title", line[0] + ": " + (line[1] || __("Not added")));
				row.type = "button";
				row.addEventListener("click", () => openForm("Distributor Profile", (profile && profile.name) || data.customer));
				wrap.appendChild(row);
			});
			const files = profile.kyc || [];
			if (!files.length) {
				wrap.appendChild(el("p", "d360-empty", __("No KYC file yet.")));
				wrap.appendChild(pill(__("+ New"), "target", () => openForm("Distributor Profile", (profile && profile.name) || data.customer)));
			}
			files.forEach((file) => {
				const row = el("button", "d360-card-title", file.document_name || __("KYC"));
				row.type = "button";
				row.addEventListener("click", () => {
					if (file.file) window.open(file.file, "_blank");
					else openForm("Distributor Profile", (profile && profile.name) || data.customer);
				});
				wrap.appendChild(row);
			});
			return wrap;
		}

		function runHomeAction(kind, data, payload) {
			if (kind === "documents") {
				editProfile(data);
				return;
			}
			if (kind === "task" && typeof showTasks === "function") {
				showTasks({ distributor: data.customer });
				return;
			}
			if (kind === "target") {
				openSetTarget({ customer: data.customer, company: data.company, target: (payload.summary || {}).target, target_source: (payload.summary || {}).target_source });
				return;
			}
			if (kind === "visit" || kind === "complaint" || kind === "statement") {
				const doctype = { visit: "Distributor Visit", complaint: "Distributor Complaint", statement: "Distributor Stock Statement" }[kind];
				frappe.route_options = { distributor: data.customer, customer: data.customer, company: data.company || "" };
				frappe.new_doc(doctype);
				return;
			}
			const fields = kind === "follow_up"
				? [{ fieldname: "promised_date", fieldtype: "Date", label: __("Promised date"), reqd: 1 }, { fieldname: "amount", fieldtype: "Currency", label: __("Amount") }, { fieldname: "utr", fieldtype: "Data", label: __("UTR") }, { fieldname: "note", fieldtype: "Small Text", label: __("Note") }]
				: kind === "claim"
					? [{ fieldname: "claim_type", fieldtype: "Select", options: "Scheme\nDamage\nExpiry", label: __("Type"), default: "Scheme" }, { fieldname: "amount", fieldtype: "Currency", label: __("Amount"), reqd: 1 }, { fieldname: "note", fieldtype: "Small Text", label: __("Note") }]
					: kind === "beat"
						? [{ fieldname: "beat_name", fieldtype: "Data", label: __("Beat"), reqd: 1 }, { fieldname: "weekday", fieldtype: "Select", options: "Monday\nTuesday\nWednesday\nThursday\nFriday\nSaturday\nSunday", label: __("Day"), default: "Monday" }, { fieldname: "van", fieldtype: "Link", options: "Van", label: __("Van") }]
						: [];
			if (!fields.length && kind === "order") {
				frappe.call({
					method: "melliflous_branding.distributor_home_records.quick_create",
					args: { customer: data.customer, company: data.company || "", kind: "order" },
					callback(response) {
						const created = (response && response.message) || {};
						if (created.name) frappe.set_route("Form", "Sales Order", created.name);
					},
				});
				return;
			}
			const dialog = new frappe.ui.Dialog({
				title: __(HOME_ACTION[kind === "follow_up" ? "ledger" : kind === "claim" ? "schemes" : "beats"][0]),
				fields: fields,
				primary_action_label: __("Save draft"),
				primary_action(values) {
					frappe.call({
						method: "melliflous_branding.distributor_home_records.quick_create",
						args: { customer: data.customer, company: data.company || "", kind: kind, values: values },
						callback(response) {
							dialog.hide();
							const created = (response && response.message) || {};
							if (created.name && created.doctype) frappe.set_route("Form", created.doctype, created.name);
						},
					});
				},
			});
			dialog.show();
		}

		function headerBand(data, profile) {
			const band = el("div", "band");
			const head = el("div", "band-head");
			const title = el("div", "band-title", data.customer_name || data.customer || __("Distributor"));
			head.appendChild(title);
			if (data.can_edit_profile) {
				head.appendChild(pill(__("Edit"), "edit-profile", () => editProfile(data)));
			}
			band.appendChild(head);
			const history = el("div", "hisab-party-history");
			band.appendChild(history);
			if (window.melliflousPartyHistory && data.customer) {
				window.melliflousPartyHistory(history, {
					party_type: "Customer",
					party: data.customer,
					company: data.company || selectedCompany(),
				});
			}
			const people = el("div", "band-people");
			people.appendChild(person(__("Account manager"), profile && profile.account_manager, true));
			people.appendChild(
				person(
					__("Salesman"),
					(profile && ((profile.salesmen && profile.salesmen.length) ? profile.salesmen.join(", ") : (profile.sales_person || profile.salesman))) || "",
					true,
					data.can_edit_profile ? () => editProfile(data) : null
				)
			);
			if (profile && (profile.area || profile.territory)) {
				people.appendChild(person(__("Area"), [profile.area, profile.territory].filter(Boolean).join(" · ")));
			}
			band.appendChild(people);
			const cardActions = el("div", "btn-row");
			if (window.melliflousInvoicingToolsOn && window.melliflousInvoicingToolsOn()) {
				cardActions.appendChild(pill(__("New Invoice"), "target", openInvoice));
			}
			if (canReceivePayment()) {
				cardActions.appendChild(pill(__("Receive payment"), "visit", () => openPayment(data)));
			}
			if (data.customer) {
				cardActions.appendChild(pill(__("Khata"), "visit", () => openKhata(data.customer)));
			}
			if (data.can_dispatch) {
				cardActions.appendChild(pill(__("Dispatch"), "stock", () => openDispatch(data.dispatch_sources || [])));
			}
			band.appendChild(cardActions);
			if (profile) {
				band.appendChild(
					el(
						"span",
						`status-pill ${profile.is_active ? "is-on" : "is-off"}`,
						profile.is_active ? __("Active") : __("Inactive")
					)
				);
			}
			if (data.division) {
				band.appendChild(el("span", "block-pill", data.division));
			}
			if (data.billing_status === "Blocked" || data.billing_status === "Blacklisted") {
				const pillNode = el("span", "block-pill", __(data.billing_status));
				pillNode.title = data.block_reason || "";
				band.appendChild(pillNode);
			}
			if (!profile) {
				band.appendChild(el("p", "band-note", __("No distributor profile yet.")));
			}
			return band;
		}

		function editProfile(data) {
			if (!data || !data.can_edit_profile || !frappe.ui || !frappe.ui.Dialog) return;
			const profile = data.profile || {};
			const dialog = new frappe.ui.Dialog({
				title: profile.name ? __("Edit distributor") : __("New distributor profile"),
				fields: [
					{
						fieldname: "sales_person",
						fieldtype: "Link",
						label: __("Sales Person"),
						options: "Sales Person",
						default: profile.sales_person || "",
					},
					{
						fieldname: "salesman",
						fieldtype: "Link",
						label: __("Salesman"),
						options: "User",
						default: profile.salesman || "",
						description: __("The desk user, when the salesman is not a Sales Person."),
					},
					{
						fieldname: "account_manager",
						fieldtype: "Link",
						label: __("Account Manager"),
						options: "User",
						default: profile.account_manager || "",
					},
					{
						fieldname: "territory",
						fieldtype: "Link",
						label: __("Territory"),
						options: "Territory",
						default: profile.territory || "",
					},
					{ fieldname: "area", fieldtype: "Data", label: __("Area"), default: profile.area || "" },
					{
						fieldname: "counters",
						fieldtype: "Int",
						label: __("Counters Served"),
						default: profile.counters || 0,
					},
					{
						fieldname: "visit_frequency",
						fieldtype: "Select",
						label: __("Visit Frequency"),
						options: "Weekly\nFortnightly\nMonthly",
						default: profile.visit_frequency || "Monthly",
						reqd: 1,
					},
					{
						fieldname: "status",
						fieldtype: "Select",
						label: __("Status"),
						options: "Active\nInactive",
						default: profile.is_active === 0 ? "Inactive" : "Active",
						reqd: 1,
					},
					{
						fieldname: "company",
						fieldtype: "Link",
						label: __("Company"),
						options: "Company",
						default: profile.company || data.company || "",
						reqd: 1,
					},
					{ fieldname: "notes", fieldtype: "Small Text", label: __("Notes"), default: profile.notes || "" },
				],
				primary_action_label: __("Save"),
				primary_action(values) {
					dialog.disable_primary_action();
					frappe
						.call({
							method: `${API}.save_distributor_profile`,
							args: { customer: data.customer, company: values.company, values },
						})
						.then(() => {
							dialog.hide();
							state = null;
							load();
						})
						.catch((error) => {
							dialog.enable_primary_action();
							show(errorText(error), true);
						});
				},
			});
			dialog.show();
		}

		function documentsPanel(data) {
			const panel = el("section", "panel");
			const head = el("div", "btn-row");
			head.appendChild(el("h2", "", __("Documents")));
			if (canWriteCustomer()) {
				head.appendChild(pill(__("Upload"), "stock", () => uploadDocument(data)));
			}
			panel.appendChild(head);
			const rows = data.documents || [];
			if (!rows.length) {
				panel.appendChild(el("p", "hint", __("No documents on this customer yet.")));
				return panel;
			}
			rows.forEach((row) => {
				const line = el("div", "doc-row");
				line.appendChild(el("strong", "", row.document_type || ""));
				if (row.document_no) line.appendChild(el("span", "", row.document_no));
				const when = row.valid_till ? prettyDate(row.valid_till) : __("No expiry");
				line.appendChild(el("span", `rag tone-${row.tone || "neutral"}`, when));
				if (row.days_left != null && row.days_left < 0) {
					line.appendChild(el("span", "cell-red", __("Expired")));
				} else if (row.tone === "amber") {
					line.appendChild(el("span", "", __("{0} days left", [String(row.days_left)])));
				}
				if (row.attach) {
					const file = el("a", "who", __("Open file"));
					file.href = row.attach;
					file.target = "_blank";
					file.rel = "noopener";
					line.appendChild(file);
				}
				if (row.notes) line.appendChild(el("span", "hint", row.notes));
				panel.appendChild(line);
			});
			return panel;
		}

		function canWriteCustomer() {
			try {
				return !!(frappe.model && frappe.model.can_write && frappe.model.can_write("Customer"));
			} catch (ignored) {
				return false;
			}
		}

		function uploadDocument(data) {
			if (!data || !data.customer || !frappe.ui || !frappe.ui.Dialog) return;
			const dialog = new frappe.ui.Dialog({
				title: __("Upload document"),
				fields: [
					{
						fieldname: "document_type",
						fieldtype: "Select",
						label: __("Document Type"),
						options:
							"GST Certificate\nPAN\nAadhaar\nAgreement\nCancelled Cheque\nShop Photo\nFSSAI Licence\nTrade Licence\nOther",
						reqd: 1,
					},
					{ fieldname: "attach", fieldtype: "Attach", label: __("Attach"), reqd: 1 },
					{
						fieldname: "document_no",
						fieldtype: "Data",
						label: __("Document No"),
						depends_on: "eval:doc.document_type!='Aadhaar'",
						description: __("Leave blank for Aadhaar. Do not type the Aadhaar number."),
					},
					{ fieldname: "valid_till", fieldtype: "Date", label: __("Valid Till") },
					{ fieldname: "notes", fieldtype: "Small Text", label: __("Notes") },
				],
				primary_action_label: __("Upload"),
				primary_action(values) {
					dialog.disable_primary_action();
					frappe
						.call({
							method: "melliflous_branding.customer_records.add_customer_document",
							args: Object.assign({ customer: data.customer }, values),
						})
						.then(() => {
							dialog.hide();
							load();
						})
						.catch((error) => {
							dialog.enable_primary_action();
							show(errorText(error), true);
						});
				},
			});
			dialog.show();
		}

		const HISTORY_TABS = [
			["billing", __("Historic billing")],
			["credits", __("Credit notes")],
			["complaints", __("Complaints")],
			["quotations", __("Quotations")],
			["benefits", __("Gifts & incentives")],
			["bought", __("Most bought")],
			["items", __("Item-wise sales")],
			["prices", __("Historic price")],
		];

		function historyPanel(history, currency) {
			const panel = el("section", "panel");
			panel.appendChild(el("h2", "", __("History")));
			const presets = el("div", "btn-row");
			["This month", "3M", "6M", "12M", "FY", "All"].forEach((name) => {
				const button = pill(__(name), "ghost", () => {
					historyPreset = name;
					load();
				});
				if (history.preset === name || (!history.preset && name === historyPreset)) button.classList.add("is-on");
				presets.appendChild(button);
			});
			panel.appendChild(presets);
			const tabs = el("div", "btn-row");
			HISTORY_TABS.forEach((tab) => {
				const button = pill(tab[1], historyTab === tab[0] ? "visit" : "ghost", () => {
					historyTab = tab[0];
					draw(state);
				});
				tabs.appendChild(button);
			});
			panel.appendChild(tabs);
			panel.appendChild(historyBody(history, currency));
			return panel;
		}

		function historyBody(history, currency) {
			const box = el("div");
			if (historyTab === "credits") return creditHistory(history.credit_notes || {}, currency);
			if (historyTab === "complaints") return complaintHistory(history.complaints || {});
			if (historyTab === "quotations") return quoteHistory(history.quotations || {}, currency);
			if (historyTab === "benefits") return benefitHistory(history.benefits || {}, currency);
			if (historyTab === "bought") return boughtHistory(history.most_bought || {}, currency);
			if (historyTab === "items") return itemHistory(history.items || {}, currency);
			if (historyTab === "prices") return priceHistory(history.prices || [], currency);
			return billingHistory(history.billing || {}, currency);
		}

		function billingHistory(billing, currency) {
			const box = el("div");
			box.appendChild(
				el(
					"p",
					"",
					__("{0} net · {1} GST · {2} grand · {3} outstanding", [
						moneyText(billing.net, currency),
						moneyText(billing.tax, currency),
						moneyText(billing.grand, currency),
						moneyText(billing.outstanding, currency),
					])
				)
			);
			box.appendChild(sparkline((billing.months || []).map((row) => ({ label: row.label, primary: row.net }))));
			box.appendChild(moneyTable(billing.invoices || [], currency));
			const drafts = billing.drafts || [];
			box.appendChild(el("h3", "", __("Draft invoices — not counted")));
			if (!drafts.length) box.appendChild(el("p", "hint", __("No draft invoices in this range.")));
			else {
				drafts.forEach((row) => {
					const line = el("p", "hint", `${row.name} · ${prettyDate(row.date)} · ${moneyText(row.grand, currency)}`);
					box.appendChild(line);
				});
			}
			return box;
		}

		function moneyTable(rows, currency) {
			const wrap = el("div", "table-wrap");
			if (!rows.length) {
				wrap.appendChild(el("p", "hint", __("No submitted invoices in this range.")));
				return wrap;
			}
			const table = el("table");
			const head = el("tr");
			[__("Invoice"), __("Date"), __("Net"), __("GST"), __("Grand"), __("Outstanding")].forEach((label) => {
				head.appendChild(el("th", "", label));
			});
			table.appendChild(head);
			rows.forEach((row) => {
				const line = el("tr", row.name ? "is-clickable" : "");
				if (row.name) line.addEventListener("click", () => openForm(row.doctype || "Sales Invoice", row.name));
				line.appendChild(el("td", "", row.name || ""));
				line.appendChild(el("td", "", prettyDate(row.date)));
				line.appendChild(el("td", "", moneyText(row.net, currency)));
				line.appendChild(el("td", "", moneyText(row.tax, currency)));
				line.appendChild(el("td", "", moneyText(row.grand, currency)));
				line.appendChild(el("td", "", moneyText(row.outstanding, currency)));
				table.appendChild(line);
			});
			wrap.appendChild(table);
			return wrap;
		}

		function creditHistory(section, currency) {
			const box = el("div");
			box.appendChild(
				el(
					"p",
					"",
					__("{0} credit notes · {1} net · {2} grand", [
						String(section.count || 0),
						moneyText(section.net, currency),
						moneyText(section.grand, currency),
					])
				)
			);
			(section.rows || []).forEach((row) => {
				const line = el("p", "");
				line.appendChild(el("span", "qpill", row.name || ""));
				line.appendChild(document.createTextNode(` ${prettyDate(row.date)} · ${moneyText(row.grand, currency)}`));
				line.style.color = "#7A45C4";
				box.appendChild(line);
			});
			if (!(section.rows || []).length) box.appendChild(el("p", "hint", __("No credit notes in this range.")));
			return box;
		}

		function complaintHistory(section) {
			const box = el("div");
			box.appendChild(el("p", "", __("{0} open", [String(section.open || 0)])));
			(section.rows || []).forEach((row) => {
				const line = el("p", "doc-row");
				line.appendChild(el("span", "", row.name || ""));
				line.appendChild(el("span", `rag tone-${row.tone || "neutral"}`, row.status || ""));
				line.appendChild(el("span", "", `${row.type || ""} · ${prettyDate(row.date)}`));
				box.appendChild(line);
			});
			if (!(section.rows || []).length) box.appendChild(el("p", "hint", __("No complaints in this range.")));
			return box;
		}

		function quoteHistory(section, currency) {
			const box = el("div");
			const conversion = section.conversion == null ? __("No quotations") : `${section.conversion}%`;
			box.appendChild(
				el("p", "", __("{0} ordered of {1} · conversion {2}", [String(section.ordered || 0), String(section.count || 0), conversion]))
			);
			(section.rows || []).forEach((row) => {
				const line = el("p", "doc-row");
				line.appendChild(el("span", "", row.name || ""));
				line.appendChild(el("span", `qpill tone-${row.tone || "grey"}`, row.status || ""));
				line.appendChild(el("span", "", `${prettyDate(row.date)} · ${moneyText(row.amount, currency)}`));
				box.appendChild(line);
			});
			return box;
		}

		function benefitHistory(section, currency) {
			const box = el("div");
			const roi = section.roi == null ? __("No primary billing in this range") : `${section.roi}%`;
			box.appendChild(
				el("p", "", __("Given {0} · ROI {1} of primary {2}", [moneyText(section.given, currency), roi, moneyText(section.primary, currency)]))
			);
			(section.by_type || []).forEach((row) => {
				box.appendChild(el("p", "", `${row.type}: ${row.count} · ${moneyText(row.value, currency)}`));
			});
			(section.rows || []).forEach((row) => {
				const line = el("p", "doc-row");
				line.appendChild(el("span", `rag tone-${row.status === "Given" ? "green" : "amber"}`, row.status || ""));
				line.appendChild(el("span", "", `${row.benefit_type} · ${prettyDate(row.date)} · ${moneyText(row.value, currency)}`));
				if (row.description) line.appendChild(el("span", "hint", row.description));
				box.appendChild(line);
			});
			if (!(section.rows || []).length) box.appendChild(el("p", "hint", __("No gifts or incentives in this range.")));
			return box;
		}

		function boughtHistory(section, currency) {
			const box = el("div");
			box.appendChild(el("h3", "", __("Top 10 by quantity")));
			box.appendChild(rankTable(section.by_qty || [], currency, "qty"));
			box.appendChild(el("h3", "", __("Top 10 by value")));
			box.appendChild(rankTable(section.by_value || [], currency, "amount"));
			return box;
		}

		function rankTable(rows, currency, field) {
			const wrap = el("div", "table-wrap");
			if (!rows.length) {
				wrap.appendChild(el("p", "hint", __("No item sales in this range.")));
				return wrap;
			}
			const table = el("table");
			const head = el("tr");
			[__("Item"), field === "qty" ? __("Qty") : __("Value"), __("Share")].forEach((label) => head.appendChild(el("th", "", label)));
			table.appendChild(head);
			rows.forEach((row) => {
				const line = el("tr");
				line.appendChild(el("td", "", row.item_name || row.item || ""));
				line.appendChild(el("td", "", field === "qty" ? String(row.qty) : moneyText(row.amount, currency)));
				line.appendChild(el("td", "", `${row.share || 0}%`));
				table.appendChild(line);
			});
			wrap.appendChild(table);
			return wrap;
		}

		function itemHistory(section, currency) {
			const box = el("div");
			const button = pill(__("Export CSV"), "quote", () => exportItems(section));
			box.appendChild(button);
			const rows = (section.rows || []).slice().sort((a, b) => itemSort(a, b));
			const wrap = el("div", "table-wrap");
			if (!rows.length) {
				wrap.appendChild(el("p", "hint", __("No item sales in this range.")));
				box.appendChild(wrap);
				return box;
			}
			const table = el("table");
			const head = el("tr");
			const nameHead = el("th", "sortable", __("Item"));
			nameHead.addEventListener("click", () => {
				itemSortKey = "item";
				itemSortDir = -itemSortDir;
				draw(state);
			});
			head.appendChild(nameHead);
			(section.months || []).forEach((month) => head.appendChild(el("th", "", `${month.label} ${month.year}`)));
			const totalHead = el("th", "sortable", __("Total"));
			totalHead.addEventListener("click", () => {
				itemSortKey = "amount";
				itemSortDir = -itemSortDir;
				draw(state);
			});
			head.appendChild(totalHead);
			head.appendChild(el("th", "", __("Trend")));
			table.appendChild(head);
			rows.forEach((row) => {
				const line = el("tr");
				line.appendChild(el("td", "", row.item_name || row.item || ""));
				(row.cells || []).forEach((cell) => {
					line.appendChild(el("td", "", `${cell.qty} · ${moneyText(cell.amount, currency)}`));
				});
				line.appendChild(el("td", "", moneyText(row.amount, currency)));
				const trend = el("td");
				trend.appendChild(miniSpark(row.spark || []));
				line.appendChild(trend);
				table.appendChild(line);
			});
			wrap.appendChild(table);
			box.appendChild(wrap);
			return box;
		}

		function priceHistory(rows, currency) {
			const box = el("div");
			if (!rows.length) {
				box.appendChild(el("p", "hint", __("No submitted item rates in this range.")));
				return box;
			}
			rows.forEach((row) => {
				const line = el("div", "doc-row");
				if (row.below_distributor) line.classList.add("cell-red");
				line.appendChild(el("strong", "", row.item_name || row.item || ""));
				line.appendChild(
					el(
						"span",
						"",
						__("min {0} · max {1} · avg {2} · last {3}", [
							moneyText(row.min, currency),
							moneyText(row.max, currency),
							moneyText(row.avg, currency),
							moneyText(row.last, currency),
						])
					)
				);
				const lists = row.lists || {};
				["Classic Distributor", "Classic Retailer", "Classic MRP", "Standard Selling"].forEach((name) => {
					if (lists[name] != null) line.appendChild(el("span", "hint", `${name} ${moneyText(lists[name], currency)}`));
				});
				const trend = el("span");
				trend.appendChild(miniSpark((row.series || []).map((point) => point.rate)));
				line.appendChild(trend);
				if (row.below_distributor) line.appendChild(el("span", "cell-red", __("Below Classic Distributor")));
				box.appendChild(line);
			});
			return box;
		}

		function exportItems(section) {
			const months = section.months || [];
			const header = ["Item"].concat(months.map((month) => `${month.label} ${month.year} qty`), months.map((month) => `${month.label} ${month.year} value`), "Total value");
			const lines = [header.map(csvEscape).join(",")];
			(section.rows || []).forEach((row) => {
				const qtyCells = (row.cells || []).map((cell) => cell.qty);
				const valueCells = (row.cells || []).map((cell) => cell.amount);
				lines.push([row.item_name || row.item].concat(qtyCells, valueCells, [row.amount]).map(csvEscape).join(","));
			});
			const blob = new Blob([`\uFEFF${lines.join("\n")}`], { type: "text/csv;charset=utf-8" });
			const link = el("a");
			link.href = URL.createObjectURL(blob);
			link.download = "item-sales.csv";
			link.click();
		}

		function person(label, value, linked, onEmpty) {
			const node = el("div", "person");
			node.appendChild(el("span", "person-label", label));
			if (linked && value) {
				const who = el("button", "person-value person-link", value);
				who.type = "button";
				who.addEventListener("click", () => openEmployee(value));
				node.appendChild(who);
			} else if (!value && onEmpty) {
				const empty = el("button", "person-value person-unset", __("Not set"));
				empty.type = "button";
				empty.addEventListener("click", onEmpty);
				node.appendChild(empty);
			} else {
				node.appendChild(el("span", "person-value", value || __("Not set")));
			}
			return node;
		}

		function kpiRow(data, signals, currency) {
			const grid = el("div", "kpi-grid");
			const quiet = signals.no_submitted_invoices;
			const primaryValue = quiet ? __(EMPTY_BILLING) : moneyText(data.primary_mtd, currency);
			const customer = data.customer || selectedDistributor();
			const month = [monthStart(), todayText()];
			const primaryCard = kpiCard(
				"primary",
				__("Primary MTD"),
				primaryValue,
				signals.primary_tone || "neutral",
				signals.achievement_pct != null ? `${signals.achievement_pct}% ${__("of target")}` : __("No target set"),
				() => openList("Sales Invoice", { customer, company: selectedCompany(), docstatus: 1, posting_date: ["Between", month] })
			);
			if (signals.target_amount) {
				primaryCard.appendChild(progress(signals.achievement_pct, signals.primary_tone));
			}
			grid.appendChild(primaryCard);
			const secondary = signals.secondary_mtd;
			grid.appendChild(
				kpiCard(
					"secondary",
					__("Secondary MTD"),
					secondary == null ? __("No van sales this period") : moneyText(secondary, currency),
					secondary == null ? "neutral" : "teal",
					"",
					() => openList("Van", { distributor: customer, van_type: "Distributor Van" })
				)
			);
			grid.appendChild(stockCard(data, signals, currency));
			const last = data.last_billing;
			grid.appendChild(
				kpiCard(
					"billing",
					__("Last billing"),
					quiet || !last
						? __(EMPTY_BILLING)
						: `${prettyDate(last.posting_date)} · ${moneyText(last.amount, currency)}`,
					signals.billing_tone || "neutral",
					data.days_since_order == null ? "" : __("{0} days ago", [String(data.days_since_order)]),
					() => openList("Sales Invoice", { customer, company: selectedCompany(), docstatus: 1 })
				)
			);
			grid.appendChild(
				kpiCard(
					"counters",
					__("Counters active"),
					data.counters == null ? __("No profile yet") : String(data.counters),
					data.counters ? "green" : "neutral",
					"",
					() => openList("Distributor Profile", { customer })
				)
			);
			const owing = kpiCard(
				"money",
				__("Outstanding"),
				quiet ? __(EMPTY_BILLING) : moneyText(data.outstanding, currency),
				signals.overdue_tone || "green",
				Number(data.overdue_amount) > 0
					? __("Overdue {0}", [moneyText(data.overdue_amount, currency)])
					: __("Nothing overdue"),
				() => openDistributorLedger(data, false)
			);
			grid.appendChild(owing);
			const due = data.profile && data.profile.next_visit_due;
			grid.appendChild(
				kpiCard(
					"visit",
					__("Next visit due"),
					due ? prettyDate(due) : __("No visit scheduled"),
					signals.visit_tone || "red",
					"",
					() => openList("Distributor Visit", { distributor: customer })
				)
			);
			const quotes = data.quotations || {};
			grid.appendChild(
				kpiCard(
					"quote",
					__("Quotations"),
					quotes.count ? moneyText(quotes.total_value, currency) : __("No quotations yet"),
					quotes.count ? "amber" : "neutral",
					quotes.count
						? __("{0} drafts · {1} submitted", [String(quotes.draft_count || 0), String(quotes.submitted_count || 0)])
						: "",
					() => openList("Quotation", { party_name: customer, company: selectedCompany() })
				)
			);
			return grid;
		}

		function quotationPanel(data, currency) {
			const panel = el("section", "panel");
			panel.appendChild(el("h2", "", __("Quotations")));
			const quotes = data.quotations || {};
			const pills = el("div", "qpill-row");
			(quotes.pills || []).forEach((pillRow) => {
				pills.appendChild(
					el("span", `qpill tone-${pillRow.tone || "grey"}`, `${pillRow.status} ${pillRow.count}`)
				);
			});
			if ((quotes.pills || []).length) panel.appendChild(pills);
			const rows = (data.tabs || {}).quotations || [];
			if (!rows.length) {
				panel.appendChild(el("p", "hint", __("No quotations for this customer yet.")));
				return panel;
			}
			panel.appendChild(docList(rows, currency));
			return panel;
		}

		function draftPanel(rows, currency) {
			const panel = el("section", "panel");
			panel.appendChild(el("h2", "", __("Draft invoices — not counted")));
			panel.appendChild(
				el("p", "hint", __("Drafts are not included in primary, the target, or outstanding."))
			);
			if (!rows.length) {
				panel.appendChild(el("p", "hint", __("No draft invoices.")));
				return panel;
			}
			panel.appendChild(docList(rows, currency));
			return panel;
		}

		function docList(rows, currency) {
			const list = el("div");
			rows.forEach((row) => {
				const card = el("div", "melliflous-card");
				const title = el("a", "who", row.name || __("Open"));
				title.href = docHref(row.doctype, row.name);
				title.addEventListener("click", (event) => {
					event.preventDefault();
					if (window.melliflousOpenDoc) window.melliflousOpenDoc(row.doctype, row.name);
					else frappe.set_route("Form", row.doctype, row.name);
				});
				card.appendChild(title);
				if (row.status) {
					card.appendChild(el("span", `qpill tone-${row.tone || "grey"}`, row.status));
				}
				const bits = [prettyDate(row.date), row.text || ""];
				if (row.amount != null) bits.push(moneyText(row.amount, currency));
				card.appendChild(el("div", "meta", bits.filter(Boolean).join(" · ")));
				list.appendChild(card);
			});
			return list;
		}

		function stockCard(data, signals, currency) {
			let value = __("No stock statement yet");
			let detail = "";
			if (data.closing_qty != null) {
				const cover = signals.cover_days;
				const coverText =
					cover == null ? "" : cover >= 999 ? __("Not moving") : __("{0} days of cover", [String(cover)]);
				value = `${Number(data.closing_qty)} · ${moneyText(data.closing_value, currency)}`;
				detail = coverText;
			}
			return kpiCard("stock", __("Stock on hand"), value, signals.cover_tone || "neutral", detail, () =>
				openList("Distributor Stock Statement", { distributor: data.customer || "" })
			);
		}

		function kpiCard(iconName, label, value, tone, detail, onClick) {
			const card = el("div", `kpi tone-${tone || "neutral"}`);
			card.setAttribute("role", "button");
			card.tabIndex = 0;
			if (onClick) {
				card.addEventListener("click", onClick);
				card.addEventListener("keydown", (event) => {
					if (event.key === "Enter" || event.key === " ") {
						event.preventDefault();
						onClick();
					}
				});
			}
			const head = el("div", "kpi-head");
			head.appendChild(glyph(iconName));
			head.appendChild(el("div", "label", label));
			card.appendChild(head);
			card.appendChild(el("div", "value", value));
			if (detail && detail.nodeType) card.appendChild(detail);
			else if (detail) card.appendChild(el("div", "detail", detail));
			return card;
		}

		function subTap(label, onClick) {
			const button = el("button", "subtap", label);
			button.type = "button";
			button.addEventListener("click", (event) => {
				event.stopPropagation();
				onClick();
			});
			return button;
		}

		function progress(pct, tone) {
			const wrap = el("div", "progress");
			const bar = el("span", `progress-bar tone-${tone || "neutral"}`);
			const width = Math.max(0, Math.min(100, Number(pct) || 0));
			bar.style.width = `${width}%`;
			wrap.appendChild(bar);
			return wrap;
		}

		function targetCard(data, signals, currency) {
			const card = el("section", "panel");
			card.appendChild(el("h2", "", __("Target and recent primary")));
			const quiet = signals.no_submitted_invoices;
			if (quiet) {
				card.appendChild(el("p", "", __(EMPTY_BILLING)));
			}
			if (signals.target_amount) {
				const targetLine = el(
					"p",
					"",
					__("{0} of {1} this month ({2}%).", [
						moneyText(data.primary_mtd, currency),
						moneyText(signals.target_amount, currency),
						String(signals.achievement_pct),
					])
				);
				card.appendChild(targetLine);
				if (signals.target_source) {
					const tone = signals.target_source === "Manual" ? "blue" : "green";
					card.appendChild(el("span", `qpill tone-${tone}`, signals.target_source));
				}
				card.appendChild(progress(signals.achievement_pct, signals.primary_tone));
			} else if (!quiet) {
				card.appendChild(el("p", "hint", __("No target is set for this month.")));
			}
			const recommendation = data.recommendation || {};
			const recommended = el(
				"p",
				"",
				__("Recommended {0}", [moneyText(signals.recommended_amount ?? recommendation.amount, currency)])
			);
			recommended.title = recommendation.basis || signals.recommendation_basis || "";
			card.appendChild(recommended);
			if (recommended.title) card.appendChild(el("p", "hint", recommended.title));
			card.appendChild(sparkline((data.chart || []).slice(-6)));
			return card;
		}

		function sparkline(rows) {
			const wrap = el("div", "spark");
			if (!rows.length) {
				wrap.appendChild(el("p", "hint", __("No billing in the last 12 months.")));
				return wrap;
			}
			const max = Math.max(1, ...rows.map((row) => Math.abs(Number(row.primary) || 0)));
			rows.forEach((row) => {
				const column = el("div", "spark-col");
				const bar = el("span", "spark-bar");
				const height = Math.max(4, (Math.abs(Number(row.primary) || 0) / max) * 100);
				bar.style.height = `${height}%`;
				column.appendChild(bar);
				column.appendChild(el("span", "spark-label", row.label || ""));
				wrap.appendChild(column);
			});
			return wrap;
		}

		function products(rows, currency) {
			if (!rows.length) return el("p", "hint", __("No product sales in the last 12 months."));
			const table = el("table");
			const head = el("tr");
			[__("Item"), __("Qty"), __("Amount"), __("Share"), __("Pace")].forEach((label) =>
				head.appendChild(el("th", "", label))
			);
			table.appendChild(head);
			rows.forEach((row) => {
				const line = el("tr", row.item ? "is-clickable" : "");
				if (row.item) line.addEventListener("click", () => openForm("Item", row.item));
				line.appendChild(el("td", "", row.item_name || row.item || ""));
				line.appendChild(el("td", "", String(row.qty ?? "")));
				line.appendChild(el("td", "", moneyText(row.amount, currency)));
				line.appendChild(el("td", "", `${row.share}%`));
				const pace = el("td");
				pace.appendChild(el("span", `badge pace-${row.pace || "no-movement"}`, paceLabel(row.pace)));
				line.appendChild(pace);
				table.appendChild(line);
			});
			const wrap = el("div", "table-wrap");
			wrap.appendChild(table);
			return wrap;
		}

		function paceLabel(pace) {
			if (pace === "fast") return __("Fast");
			if (pace === "slow") return __("Slow");
			return __("No movement");
		}

		function mix(data) {
			const items = data.items || [];
			const months = data.months || [];
			if (!items.length) return el("p", "hint", __("No product mix in the last 12 months."));
			const table = el("table");
			const head = el("tr");
			head.appendChild(el("th", "", __("Item")));
			months.forEach((month) => head.appendChild(el("th", "", `${month.label} ${String(month.year || "").slice(2)}`)));
			table.appendChild(head);
			items.forEach((item) => {
				const line = el("tr");
				line.appendChild(el("td", "", item.item_name || item.item || ""));
				(item.shares || []).forEach((share) => {
					line.appendChild(el("td", "", share == null ? "—" : `${share}%`));
				});
				table.appendChild(line);
			});
			const wrap = el("div", "table-wrap");
			wrap.appendChild(table);
			return wrap;
		}

		function timeline(tabs, currency) {
			const kinds = [
				["invoices", "invoice", __("Invoice")],
				["draft_invoices", "draft", __("Draft invoice")],
				["credit_notes", "credit", __("Credit note")],
				["quotations", "quotation", __("Quotation")],
				["sales_orders", "order", __("Sales order")],
				["payments", "payment", __("Payment")],
				["visits", "visit", __("Visit")],
				["complaints", "complaint", __("Complaint")],
			];
			const rows = [];
			kinds.forEach((kind) => {
				(tabs[kind[0]] || []).forEach((row) => {
					rows.push({ kind: kind[1], kindLabel: kind[2], row: row });
				});
			});
			rows.sort((left, right) => String(right.row.date || "").localeCompare(String(left.row.date || "")));
			const list = el("div", "timeline");
			if (!rows.length) {
				list.appendChild(el("p", "hint", __("No visits, invoices, or complaints yet.")));
				return list;
			}
			rows.slice(0, 18).forEach((entry) => {
				const item = el("div", `event kind-${entry.kind}`);
				item.appendChild(el("span", "event-mark", entry.kindLabel.slice(0, 1)));
				const copy = el("div");
				const title = el("a", "who", entry.row.name || entry.kindLabel);
				title.href = docHref(entry.row.doctype, entry.row.name);
				title.addEventListener("click", (event) => {
					event.preventDefault();
					if (window.melliflousOpenDoc) window.melliflousOpenDoc(entry.row.doctype, entry.row.name);
					else frappe.set_route("Form", entry.row.doctype, entry.row.name);
				});
				copy.appendChild(title);
				const bits = [entry.kindLabel, prettyDate(entry.row.date), entry.row.text || ""];
				if (entry.row.amount != null) bits.push(moneyText(entry.row.amount, currency));
				copy.appendChild(el("div", "meta", bits.filter(Boolean).join(" · ")));
				item.appendChild(copy);
				list.appendChild(item);
			});
			return list;
		}

		function buyingCards(buying, currency) {
			const grid = el("div", "kpi-grid");
			grid.appendChild(kpiCard("primary", __("Orders, 12 months"), String(buying.order_count || 0), buying.order_count ? "green" : "neutral"));
			grid.appendChild(
				kpiCard(
					"billing",
					__("Average order value"),
					buying.order_count ? moneyText(buying.average_order_value, currency) : __(EMPTY_BILLING),
					"neutral"
				)
			);
			grid.appendChild(
				kpiCard(
					"visit",
					__("Average days between orders"),
					buying.average_days_between == null ? "—" : String(buying.average_days_between),
					"neutral"
				)
			);
			grid.appendChild(kpiCard("secondary", __("Orders per month"), String(buying.orders_per_month || 0), "teal"));
			return grid;
		}

		function chart(rows) {
			const wrap = el("div", "chart");
			const legendRow = el("div", "legend");
			legendRow.appendChild(swatch("primary", __("Primary")));
			legendRow.appendChild(swatch("secondary", __("Secondary")));
			wrap.appendChild(legendRow);
			const values = [];
			rows.forEach((row) => {
				values.push(Math.abs(Number(row.primary) || 0));
				if (row.secondary != null) values.push(Math.abs(Number(row.secondary) || 0));
			});
			const max = Math.max(1, ...values);
			const anyPrimary = rows.some((row) => Number(row.primary));
			if (!rows.length || !anyPrimary) {
				wrap.appendChild(el("p", "hint", __(EMPTY_BILLING)));
			}
			rows.forEach((row) => {
				const line = el("div", "month-row");
				line.appendChild(el("div", "month-label", `${row.label || ""} ${String(row.year || "").slice(2)}`));
				const track = el("div", "bar-track");
				track.appendChild(bar("primary", row.primary, max));
				track.appendChild(bar("secondary", row.secondary, max));
				line.appendChild(track);
				wrap.appendChild(line);
			});
			wrap.appendChild(el("p", "hint", __("A month with no van item lines has no secondary bar.")));
			return wrap;
		}

		function swatch(kind, label) {
			return el("span", `swatch ${kind}`, label);
		}

		function bar(kind, value, max) {
			const row = el("div", "bar-line");
			if (value == null) {
				row.appendChild(el("span", "bar-value", "—"));
				return row;
			}
			const number = Number(value) || 0;
			const width = Math.max(0, Math.min(100, (Math.abs(number) / max) * 100));
			const graphic = el("span", `bar ${kind}`);
			graphic.style.width = `${width}%`;
			row.appendChild(graphic);
			row.appendChild(el("span", "bar-value", number.toLocaleString(undefined, { maximumFractionDigits: 0 })));
			return row;
		}

		let activeTab = "invoices";

		function drawTabs(tabs, currency) {
			const chips = el("div", "chips");
			const list = el("div");
			function paint() {
				chips.replaceChildren();
				TABS.forEach((entry) => {
					const button = el("button", "btn btn-default", __(entry[1]));
					button.type = "button";
					button.classList.toggle("is-on", entry[0] === activeTab);
					button.addEventListener("click", () => {
						activeTab = entry[0];
						paint();
					});
					chips.appendChild(button);
				});
				list.replaceChildren();
				const rows = tabs[activeTab] || [];
				if (!rows.length) {
					const empty = el("div", "d360-empty");
					empty.appendChild(el("p", "hint", entryEmpty(activeTab) || __("Nothing here yet.")));
					const created = newDocForTab(activeTab);
					if (created) empty.appendChild(pill(__("+ New"), "target", () => openNew(created[0], created[1])));
					list.appendChild(empty);
					return;
				}
				rows.forEach((row) => {
					const card = el("div", "melliflous-card is-clickable");
					if (row.doctype && row.name) card.addEventListener("click", () => openForm(row.doctype, row.name));
					const title = el("a", "who", row.name || __("Open"));
					title.href = docHref(row.doctype, row.name);
					title.addEventListener("click", (event) => {
						event.preventDefault();
						event.stopPropagation();
						openForm(row.doctype, row.name);
					});
					card.appendChild(title);
					const bits = [prettyDate(row.date), row.text || ""];
					if (row.amount != null) bits.push(moneyText(row.amount, currency));
					card.appendChild(el("div", "meta", bits.filter(Boolean).join(" · ")));
					list.appendChild(card);
				});
			}
			(recordHost || body).appendChild(chips);
			(recordHost || body).appendChild(list);
			paint();
		}

		function newDocForTab(tab) {
			const customer = selectedDistributor();
			const company = selectedCompany();
			const made = {
				invoices: ["Sales Invoice", { customer, company }],
				draft_invoices: ["Sales Invoice", { customer, company }],
				credit_notes: ["Sales Invoice", { customer, company, is_return: 1 }],
				quotations: ["Quotation", { quotation_to: "Customer", party_name: customer, company }],
				sales_orders: ["Sales Order", { customer, company }],
				payments: ["Payment Entry", { party_type: "Customer", party: customer, company, payment_type: "Receive" }],
				visits: ["Distributor Visit", { distributor: customer, company }],
				statements: ["Distributor Stock Statement", { distributor: customer, company }],
				complaints: ["Distributor Complaint", { distributor: customer, company }],
			};
			return made[tab] || null;
		}

		function entryEmpty(tab) {
			if (tab === "invoices" || tab === "credit_notes") return __(EMPTY_BILLING);
			if (tab === "visits") return __("No visits yet.");
			if (tab === "statements") return __("No stock statement yet.");
			if (tab === "complaints") return __("No complaints. That is a good month.");
			if (tab === "payments") return __("No payments recorded yet.");
			if (tab === "quotations") return __("No quotations for this customer yet.");
			if (tab === "sales_orders") return __("No sales orders for this customer yet.");
			if (tab === "draft_invoices") return __("No draft invoices.");
			return "";
		}

		function legend() {
			const box = el("section", "legend-box");
			box.appendChild(el("h2", "", __("Colour key")));
			const items = [
				["green", __("On track: target at 100% or more, stock cover 7–30 days, billed within 7 days, visit still ahead.")],
				["amber", __("Watch: target 70–99%, cover under 7 or 30–45 days, last bill 8–15 days ago, visit due today.")],
				["red", __("Act: target under 70%, cover at 0 or over 45 days, no bill for 16 days, visit overdue, or money overdue.")],
				["fast", __("Fast: recent product sales are holding or growing.")],
				["slow", __("Slow: recent product sales have fallen.")],
				["still", __("No movement: nothing sold in the last three months.")],
			];
			items.forEach((item) => {
				const row = el("div", "legend-row");
				row.appendChild(el("span", `legend-dot tone-${item[0]}`));
				row.appendChild(el("span", "", item[1]));
				box.appendChild(row);
			});
			box.appendChild(
				el(
					"p",
					"hint",
					__(
						"Timeline: visits blue, invoices green, draft invoices grey, credit notes purple, quotations amber, sales orders teal, payments green, complaints red."
					)
				)
			);
			return box;
		}

		function canSetTargets() {
			try {
				if (frappe.model && frappe.model.can_create) {
					return !!frappe.model.can_create("Customer Primary Target");
				}
			} catch (ignored) {
				/* the server still refuses a Sales User */
			}
			return true;
		}

		let pipelineFlight = null;
		let pipelineFlightKey = "";

		function loadPipeline() {
			window.melliflousDistributorPipelineReload = loadPipeline;
			viewMode = "all";
			bookMode = false;
			paintChrome();
			const current = ++requestId;
			body.replaceChildren();
			body.appendChild(el("p", "", __("Loading…")));
			note.hidden = true;
			const args = {
				company: selectedCompany(),
				territory: pipelineTerritory,
				stage: pipelineStage,
				division: filters.division || "",
			};
			if (pipelineMonth) args.month = pipelineMonth;
			const flightKey = JSON.stringify(args);
			function endFlight() {
				if (pipelineFlightKey === flightKey) pipelineFlight = null;
			}
			function paintPipeline(response, error) {
				endFlight();
				if (current !== requestId) return;
				if (error) {
					showSectionError(error, "The pipeline could not be loaded.");
					return;
				}
				drawPipeline((response && response.message) || {});
			}
			if (pipelineFlight && pipelineFlightKey === flightKey) {
				pipelineFlight.then(
					(response) => paintPipeline(response),
					(error) => paintPipeline(null, error)
				);
				return;
			}
			pipelineFlightKey = flightKey;
			pipelineFlight = frappe.call({
				method: "melliflous_branding.pipeline_records.distributor_pipeline",
				args: args,
				silent: true,
				error() {},
			});
			pipelineFlight.then(
				(response) => paintPipeline(response),
				(error) => paintPipeline(null, error)
			);
		}

		function drawPipeline(data) {
			pipelinePayload = data;
			paintChrome();
			body.replaceChildren();
			const switchRow = el("div", "btn-row");
			switchRow.appendChild(pill(__("Book"), "visit", () => loadAll()));
			body.appendChild(switchRow);
			body.appendChild(pipelineFilters(data));
			body.appendChild(
				el(
					"p",
					"hint",
					__(
						"Every customer with a quotation, order, or invoice is on the board, even without a Distributor profile. No profile is marked on the card. Nothing on this board is submitted for you."
					)
				)
			);
			const board = el("div", "pipe-board");
			let columns = data.stages || [];
			if (pipelineStage) columns = columns.filter((column) => column.key === pipelineStage);
			columns.forEach((column) => board.appendChild(pipelineColumn(column, data)));
			body.appendChild(board);
			if (!(data.stages || []).some((column) => (column.cards || []).length)) {
				body.appendChild(el("p", "hint", __("No distributors are in the pipeline for this month.")));
			}
			refreshTaskBadges();
		}

		function pipelineFilters(data) {
			const row = el("div", "pipe-filters d360-pipe-filters");
			const territory = el("select", "form-control");
			territory.appendChild(optionNode("", __("All territories")));
			(data.territories || []).forEach((name) => territory.appendChild(optionNode(name, name)));
			territory.value = pipelineTerritory;
			territory.addEventListener("change", () => {
				pipelineTerritory = territory.value;
				loadPipeline();
			});
			const month = el("input", "form-control");
			month.type = "month";
			month.value = String(pipelineMonth || data.month || "").slice(0, 7);
			month.addEventListener("change", () => {
				pipelineMonth = month.value ? `${month.value}-01` : "";
				loadPipeline();
			});
			const stage = el("select", "form-control");
			stage.appendChild(optionNode("", __("All stages")));
			(data.stages || []).forEach((column) => stage.appendChild(optionNode(column.key, column.label)));
			stage.value = pipelineStage;
			stage.addEventListener("change", () => {
				pipelineStage = stage.value;
				loadPipeline();
			});
			row.appendChild(territory);
			row.appendChild(month);
			row.appendChild(stage);
			return row;
		}

		function optionNode(value, label) {
			const node = el("option", "", label);
			node.value = value;
			return node;
		}

		function pipelineColumn(column, data) {
			const col = el("section", `pipe-col stage-${column.colour || "slate"}`);
			const head = el("div", `pipe-head is-clickable stage-${column.colour || "slate"}`);
			head.addEventListener("click", () => openStageList(column));
			head.appendChild(el("span", "", column.label || ""));
			head.appendChild(
				el("span", "pipe-count", __("{0} · {1}", [String(column.count || 0), moneyText(column.total, data.currency)]))
			);
			col.appendChild(head);
			(column.cards || []).forEach((card) => col.appendChild(pipelineCard(card, data)));
			return col;
		}

		function pipelineCard(card, data) {
			const tone = card.payment_status === "part_paid" ? "is-part" : card.payment_status === "overdue" ? "is-overdue" : "";
			const box = el("article", `pipe-card ${tone}`.trim());
			if (card.customer) box.setAttribute("data-task-distributor", card.customer);
			box.style.borderLeftColor = card.hex || "#64748b";
			const title = el("div", "pipe-name", card.customer_name || card.customer || "");
			title.style.cursor = "pointer";
			title.addEventListener("click", (event) => {
				event.stopPropagation();
				if (card.customer && distributorControl.set_value) {
					distributorControl.set_value(card.customer);
					showOne();
				}
			});
			if (card.stuck) {
				const badge = el("span", "pipe-stuck", __("Stuck"));
				badge.title = card.stuck_reason || "";
				title.appendChild(badge);
			}
			if (card.has_profile === false) title.appendChild(el("span", "pipe-quiet", __("Create profile")));
			const count = Number(card.document_count || (card.documents || card.orders || []).length || 0);
			if (count > 1) title.appendChild(el("span", "pipe-count", String(count)));
			box.appendChild(title);
			const bits = [moneyText(card.amount, data.currency)];
			if (card.payment_status === "part_paid") bits.push(__("Part paid"));
			if (card.payment_status === "overdue") bits.push(__("Overdue"));
			if (card.payment_status === "paid") bits.push(__("Paid"));
			if (card.dispatch_text) bits.push(card.dispatch_text);
			box.appendChild(el("div", "pipe-meta", bits.filter(Boolean).join(" · ")));
			box.appendChild(pipeBar(__("Primary"), card.primary));
			box.appendChild(pipeBar(__("Secondary"), card.secondary));
			const docs = card.documents && card.documents.length ? card.documents : card.orders || [];
			if (!docs.length && card.order_no) {
				docs.push({
					doctype: card.order_doctype,
					name: card.order_no,
					stage: card.stage,
					stage_label: card.stage_label,
					amount: card.amount,
					days: card.days,
					stuck: card.stuck,
					colour: card.colour,
				});
			}
			docs.forEach((order) => box.appendChild(pipelineDocument(card, order, data)));
			return box;
		}

		function pipelineDocument(card, order, data) {
			const row = el("div", `pipe-order stage-${order.colour || "slate"}`);
			row.addEventListener("click", (event) => {
				event.stopPropagation();
				if (order.doctype && order.name) openForm(order.doctype, order.name);
				else openForm(card.order_doctype, card.order_no);
			});
			const shown = order.effective_total != null ? order.effective_total : order.amount;
			const orderBits = [order.stage_label, order.name, moneyText(shown, data.currency), __("{0}d", [String(order.days || 0)])];
			if (order.net && Math.abs(Number(order.net) - Number(shown)) > 0.5) orderBits.push(__("Net {0}", [moneyText(order.net, data.currency)]));
			if (order.stuck) orderBits.push(__("Stuck"));
			if (order.settled) orderBits.push(__("Settled"));
			row.appendChild(el("div", "pipe-meta", orderBits.filter(Boolean).join(" · ")));
			const marks = stageMarks(order);
			if (marks) row.appendChild(marks);
			if ((order.stage || card.stage) === "payment" || order.payment_status) row.appendChild(settlementLine(order, data));
			const actions = el("div", "pipe-actions");
			actions.addEventListener("click", (event) => event.stopPropagation());
			const next = pill(__("Next"), "target", (event) => {
				event.stopPropagation();
				moveStage(card, order, "");
			});
			next.style.minHeight = "44px";
			actions.appendChild(next);
			if (order.stuck || card.stuck) {
				const clear = pill(__("Clear stuck"), "visit", (event) => {
					event.stopPropagation();
					moveStage(card, order, "clear");
				});
				clear.style.minHeight = "44px";
				actions.appendChild(clear);
			}
			actions.appendChild(stageSelect(card, order, data));
			if ((order.stage || card.stage) === "payment") {
				const details = pill(__("Details"), "visit", (event) => {
					event.stopPropagation();
					openInvoicePayments(card, order);
				});
				details.style.minHeight = "44px";
				actions.appendChild(details);
			}
			if (data.can_dispatch && ["sales_order", "invoiced", "goods_ready"].includes(order.stage || card.stage)) {
				const button = pill(__("Dispatch"), "stock", (event) => {
					event.stopPropagation();
					moveStage(card, order, "dispatched");
				});
				button.style.minHeight = "44px";
				actions.appendChild(button);
			}
			row.appendChild(actions);
			return row;
		}

		function stageSelect(card, order, data) {
			const select = el("select", "pipe-move");
			select.style.minHeight = "44px";
			select.appendChild(optionNode("", __("Move to…")));
			(data.stages || []).forEach((column) => {
				if (!column.key || column.key === "none") return;
				select.appendChild(optionNode(column.key, column.label));
			});
			select.addEventListener("click", (event) => event.stopPropagation());
			select.addEventListener("change", (event) => {
				event.stopPropagation();
				const target = select.value;
				select.value = "";
				if (target) moveStage(card, order, target);
			});
			return select;
		}

		const PIPE_FLOW = ["quotation", "sales_order", "goods_ready", "invoiced", "dispatched", "payment"];

		function settlementLine(order, data) {
			const collected = Number(order.collected || 0);
			const pending = Number(order.pending != null ? order.pending : 0);
			const pct = Math.max(0, Math.min(100, Number(order.percent) || 0));
			const line = el("button", "pipe-settle");
			line.type = "button";
			line.style.cssText = "display:block;width:100%;text-align:left;border:0;background:transparent;padding:4px 0;min-height:44px";
			line.textContent = __("Collected {0} · Pending {1} ({2}%)", [moneyText(collected, data.currency), moneyText(pending, data.currency), String(Math.round(pct))]);
			const track = el("div", "pipe-track");
			const fill = el("span", "pipe-fill tone-" + (order.settled ? "green" : pct >= 50 ? "amber" : "red"));
			fill.style.width = pct + "%";
			track.appendChild(fill);
			line.appendChild(track);
			line.addEventListener("click", (event) => {
				event.stopPropagation();
				openInvoicePayments(null, order);
			});
			return line;
		}

		function paymentBlock(order, target) {
			if (!order || order.stage !== "payment") return "";
			const pending = Number(order.pending != null ? order.pending : 0);
			if (pending <= 1) return "";
			if (!target || target === "payment" || target === "next") return "";
			return __("{0} is still pending. Clear it with a Payment Entry or a Credit Note before leaving Payments.", [moneyText(pending)]);
		}

		function nextPipeStage(stage) {
			const index = PIPE_FLOW.indexOf(stage);
			if (index < 0) return stage || "quotation";
			if (index + 1 >= PIPE_FLOW.length) return "payment";
			return PIPE_FLOW[index + 1];
		}

		function stageLabel(data, key) {
			const match = ((data && data.stages) || []).find((column) => column.key === key);
			return (match && match.label) || key || "";
		}

		function refreshPipeTotals(data) {
			(data.stages || []).forEach((column) => {
				let count = 0;
				let total = 0;
				(column.cards || []).forEach((card) => {
					const docs = card.documents || [];
					count += docs.length || (card.order_no ? 1 : 0);
					const amount = docs.reduce((sum, row) => sum + (Number(row.effective_total != null ? row.effective_total : row.amount) || 0), 0);
					card.amount = amount;
					card.document_count = docs.length;
					total += amount;
				});
				column.count = count;
				column.total = total;
			});
		}

		function applyOptimisticMove(data, card, order, target) {
			if (!data || !card || !order) return false;
			const wanted = target === "clear" ? "clear" : target ? target : nextPipeStage(order.stage);
			if (wanted === order.stage) return false;
			const source = (data.stages || []).find((column) => (column.cards || []).includes(card)) || (data.stages || []).find((column) => column.key === (order.stage || card.stage));
			if (!source) return false;
			const docs = card.documents && card.documents.length ? card.documents : [];
			const index = docs.indexOf(order);
			if (index >= 0) docs.splice(index, 1);
			card.documents = docs;
			card.orders = docs.length > 1 ? docs : [];
			if (!docs.length) source.cards = (source.cards || []).filter((row) => row !== card);
			if (wanted === "clear") {
				refreshPipeTotals(data);
				return true;
			}
			const moved = Object.assign({}, order, { stage: wanted, stage_label: stageLabel(data, wanted) });
			const destination = (data.stages || []).find((column) => column.key === wanted);
			if (!destination) return false;
			let home = (destination.cards || []).find((row) => row.customer === card.customer);
			if (!home) {
				home = Object.assign({}, card, { documents: [], orders: [], stage: wanted, stage_label: moved.stage_label, stuck: false });
				destination.cards = destination.cards || [];
				destination.cards.unshift(home);
			}
			home.documents = (home.documents || []).concat([moved]);
			home.orders = home.documents.length > 1 ? home.documents : [];
			home.stage = wanted;
			home.stage_label = moved.stage_label;
			refreshPipeTotals(data);
			return true;
		}

		function flashSaved() {
			let node = body.querySelector(".pipe-saved");
			if (!node) {
				node = el("p", "pipe-saved", __("Saved"));
				node.style.cssText = "margin:0;color:#15803d;font-size:12px";
				body.prepend(node);
			}
			node.hidden = false;
			window.setTimeout(() => {
				if (node) node.hidden = true;
			}, 1200);
		}

		function dayMonth(iso) {
			const parts = String(iso || "").slice(0, 10).split("-");
			if (parts.length < 3 || parts[0].length < 4) return "";
			return `${parts[2]}-${parts[1]}`;
		}

		function stageMarks(order) {
			const bits = [];
			if (order.goods_ready_date) bits.push(__("Ready {0}", [dayMonth(order.goods_ready_date)]));
			else if (order.scheduled_date) bits.push(__("Scheduled {0}", [dayMonth(order.scheduled_date)]));
			if (order.dispatch_date && (order.stage === "dispatched" || order.stage === "payment")) bits.push(__("Dispatched {0}", [dayMonth(order.dispatch_date)]));
			if (order.eway_bill) bits.push(__("EWB {0}", [order.eway_bill]));
			else if (order.eway_pending) bits.push(__("E-way pending"));
			if (!bits.length) return null;
			const line = el("div", "pipe-meta", bits.join(" · "));
			if (order.scheduled_overdue) line.style.color = "#dc2626";
			return line;
		}

		function todayIso() {
			if (window.frappe && frappe.datetime && frappe.datetime.get_today) return frappe.datetime.get_today();
			return new Date().toISOString().slice(0, 10);
		}

		function moveStage(card, order, target) {
			const doctype = (order && order.doctype) || card.order_doctype;
			const name = (order && order.name) || card.order_no;
			if (!doctype || !name) return;
			const blocked = paymentBlock(order, target);
			if (blocked) {
				show(blocked, true);
				return;
			}
			const current = (order && order.stage) || (card && card.stage) || "";
			const dest = target && target !== "clear" ? target : target === "clear" ? "clear" : nextPipeStage(current);
			const back = dest !== "clear" && PIPE_FLOW.indexOf(current) >= 0 && PIPE_FLOW.indexOf(dest) >= 0 && PIPE_FLOW.indexOf(dest) < PIPE_FLOW.indexOf(current);
			if (back && window.frappe && frappe.confirm) {
				frappe.confirm(__("Move this card back to {0}?", [stageLabel(pipelinePayload, dest)]), () => sendMove(card, order, target, {}));
				return;
			}
			if (dest === "goods_ready") {
				askGoodsReady(card, order, target);
				return;
			}
			if (dest === "dispatched") {
				askDispatch(card, order, target);
				return;
			}
			if (dest === "payment") {
				openPayment(card);
				return;
			}
			if (dest === "invoiced" && !invoiceAlreadyLinked(order, card)) {
				const ready = PIPE_FLOW.indexOf(current) >= PIPE_FLOW.indexOf("goods_ready") || order.goods_ready || order.goods_ready_date;
				if (!ready) {
					show(__("Mark the goods ready before invoicing."), true);
					return;
				}
				offerInvoice(card, order, __("A submitted sales invoice has to be linked before this order is invoiced."));
				return;
			}
			sendMove(card, order, target, {});
		}

		function invoiceAlreadyLinked(order, card) {
			if ((order && order.doctype) === "Sales Invoice" || (card && card.order_doctype) === "Sales Invoice") return true;
			return Boolean(order && order.invoice_name);
		}

		function askGoodsReady(card, order, target) {
			if (!window.frappe || !frappe.ui || !frappe.ui.Dialog) {
				sendMove(card, order, target, { goods_ready_date: todayIso() });
				return;
			}
			const dialog = new frappe.ui.Dialog({
				title: __("Goods ready"),
				fields: [
					{ fieldname: "goods_ready_date", fieldtype: "Date", label: __("Goods ready date"), default: todayIso() },
					{ fieldname: "scheduled_date", fieldtype: "Date", label: __("Schedule for date"), description: __("A future date keeps the card in process.") },
				],
				primary_action_label: __("Save"),
				primary_action(values) {
					const ready = values.goods_ready_date || "";
					const scheduled = values.scheduled_date || "";
					if (scheduled && !ready) {
						if (scheduled <= todayIso()) {
							frappe.msgprint(__("Schedule for a future date, or enter the goods ready date."));
							return;
						}
						dialog.hide();
						sendMove(card, order, "goods_ready", { scheduled_date: scheduled });
						return;
					}
					if (!ready) {
						frappe.msgprint(__("Enter the goods ready date."));
						return;
					}
					dialog.hide();
					sendMove(card, order, target || "goods_ready", { goods_ready_date: ready });
				},
			});
			dialog.show();
		}

		function askDispatch(card, order, target) {
			const open = (hints) => {
				const found = hints || {};
				if (!window.frappe || !frappe.ui || !frappe.ui.Dialog) {
					sendMove(card, order, target, { dispatch_date: todayIso(), eway_bill: found.eway_bill || "", vehicle_no: found.vehicle_no || "" });
					return;
				}
				const dialog = new frappe.ui.Dialog({
					title: __("Dispatched"),
					fields: [
						{ fieldname: "dispatch_date", fieldtype: "Date", label: __("Dispatch date"), reqd: 1, default: todayIso() },
						{ fieldname: "eway_bill", fieldtype: "Data", label: __("E-way bill no"), default: found.eway_bill || order.eway_bill || "" },
						{ fieldname: "vehicle_no", fieldtype: "Data", label: __("Vehicle no"), default: found.vehicle_no || order.vehicle || "" },
					],
					primary_action_label: __("Save"),
					primary_action(values) {
						if (!values.dispatch_date) {
							frappe.msgprint(__("Dispatch date is required."));
							return;
						}
						dialog.hide();
						sendMove(card, order, target || "dispatched", {
							dispatch_date: values.dispatch_date,
							eway_bill: values.eway_bill || "",
							vehicle_no: values.vehicle_no || "",
						});
					},
				});
				dialog.show();
			};
			frappe.call({
				method: "melliflous_branding.pipeline_records.dispatch_hints",
				args: { source_doctype: (order && order.doctype) || card.order_doctype, source_name: (order && order.name) || card.order_no },
				callback(response) {
					open((response && response.message) || {});
				},
				error() {
					open({});
				},
			});
		}

		function offerInvoice(card, order, text) {
			const doctype = (order && order.doctype) || card.order_doctype;
			const name = (order && order.name) || card.order_no;
			if (!window.frappe || !frappe.ui || !frappe.ui.Dialog) {
				show(text, true);
				return;
			}
			const dialog = new frappe.ui.Dialog({
				title: __("Invoice needed"),
				fields: [{ fieldname: "note", fieldtype: "HTML", options: `<p>${text}</p>` }],
				primary_action_label: __("Create invoice"),
				primary_action() {
					dialog.hide();
					frappe.call({
						method: "melliflous_branding.pipeline_records.draft_sales_invoice",
						args: { source_doctype: doctype, source_name: name },
						callback(response) {
							const created = (response && response.message) || {};
							if (created.name) frappe.set_route("Form", "Sales Invoice", created.name);
							else show(created.error || __("Could not draft the invoice."), true);
						},
						error(err) {
							show(errorText(err), true);
						},
					});
				},
			});
			dialog.show();
		}

		function sendMove(card, order, target, extra) {
			const doctype = (order && order.doctype) || card.order_doctype;
			const name = (order && order.name) || card.order_no;
			const snapshot = pipelinePayload ? JSON.parse(JSON.stringify(pipelinePayload)) : null;
			if (!(extra && extra.scheduled_date) && pipelinePayload && applyOptimisticMove(pipelinePayload, card, order, target)) {
				drawPipeline(pipelinePayload);
				flashSaved();
			}
			frappe.call({
				method: "melliflous_branding.pipeline_records.make_pipeline_move",
				args: Object.assign({ source_doctype: doctype, source_name: name, target: target || "" }, extra || {}),
				callback(response) {
					const message = (response && response.message) || {};
					if (message.exc || message.error) {
						if (snapshot) drawPipeline(snapshot);
						if (String(message.error || "").indexOf("submitted sales invoice") >= 0) offerInvoice(card, order, message.error);
						else show(message.error || __("Could not move that order."), true);
						return;
					}
					if (message.action === "receive_payment") openPayment(card);
					else if (message.created && message.created.name) show(__("Draft {0} {1}", [message.created.doctype, message.created.name]));
					else if (message.created && message.created.error) {
						if (snapshot) drawPipeline(snapshot);
						show(message.created.error, true);
					}
				},
				error(err) {
					if (snapshot) drawPipeline(snapshot);
					const text = errorText(err);
					if (text.indexOf("submitted sales invoice") >= 0) offerInvoice(card, order, text);
					else show(text, true);
				},
			});
		}

		function openInvoicePayments(card, order) {
			const name = (order && order.name) || (card && card.order_no);
			if (!name) return;
			frappe.call({
				method: "melliflous_branding.pipeline_records.invoice_payment_details",
				args: { invoice: name },
				callback(response) {
					const data = (response && response.message) || {};
					if (!window.frappe || !frappe.ui || !frappe.ui.Dialog) return;
					const dialog = new frappe.ui.Dialog({
						title: __("Payment details"),
						size: "large",
						fields: [{ fieldname: "body", fieldtype: "HTML" }],
					});
					const host = dialog.fields_dict.body.$wrapper.get ? dialog.fields_dict.body.$wrapper.get(0) : dialog.fields_dict.body.$wrapper;
					host.innerHTML = "";
					host.appendChild(paymentDetails(data, card));
					dialog.show();
				},
			});
		}

		function paymentDetails(data, card) {
			const wrap = el("div", "pipe-pay");
			wrap.appendChild(el("p", "", [data.invoice, data.customer, data.invoice_date, data.due_date].filter(Boolean).join(" · ")));
			wrap.appendChild(el("p", "", __("Effective Total {0} · Collected {1} · Credit Notes {2} · Pending {3}", [
				moneyText(data.effective_total),
				moneyText(data.collected),
				moneyText(data.credit_notes_total),
				moneyText(data.pending),
			])));
			if (data.net) wrap.appendChild(el("p", "", __("Net {0}", [moneyText(data.net)])));
			if (data.settled) wrap.appendChild(el("p", "", __("Settled")));
			wrap.appendChild(el("h3", "", __("Payment Entries")));
			wrap.appendChild(detailTable([__("Voucher"), __("Date"), __("Mode"), __("Reference"), __("Allocated")], (data.payments || []).map((row) => [row.voucher, row.date, row.mode, row.reference, moneyText(row.allocated)])));
			wrap.appendChild(el("h3", "", __("Credit Notes")));
			wrap.appendChild(detailTable([__("Voucher"), __("Date"), __("Return amount")], (data.credit_notes || []).map((row) => [row.voucher, row.date, moneyText(row.amount)])));
			const actions = el("div", "pipe-actions");
			actions.appendChild(pill(__("Receive Payment"), "target", () => openPayment(card || { customer: data.customer_id, company: data.company })));
			actions.appendChild(pill(__("Issue Credit Note"), "visit", () => frappe.new_doc && frappe.new_doc("Sales Invoice", { customer: data.customer_id, is_return: 1, return_against: data.invoice })));
			actions.appendChild(pill(__("Open Invoice"), "stock", () => openForm("Sales Invoice", data.invoice)));
			actions.appendChild(pill(__("Open Khata"), "visit", () => openKhata(data.customer_id)));
			wrap.appendChild(actions);
			return wrap;
		}

		function detailTable(header, rows) {
			const table = el("table", "mx-table");
			const head = document.createElement("tr");
			header.forEach((label) => head.appendChild(el("th", "", label)));
			table.appendChild(head);
			(rows || []).forEach((row) => {
				const line = document.createElement("tr");
				row.forEach((value) => line.appendChild(el("td", "", value || "")));
				table.appendChild(line);
			});
			if (!(rows || []).length) {
				const line = document.createElement("tr");
				line.appendChild(el("td", "", __("None")));
				table.appendChild(line);
			}
			return table;
		}

		function pipeBar(label, progress) {
			const wrap = el("div", "pipe-target");
			wrap.appendChild(el("span", "pipe-target-label", label));
			if (!progress || progress.target == null) {
				wrap.appendChild(el("span", "pipe-target-empty", __("No target")));
				return wrap;
			}
			const track = el("div", "pipe-track");
			const bar = el("span", `pipe-fill tone-${progress.tone || "neutral"}`);
			const pct = Math.max(0, Math.min(100, Number(progress.pct) || 0));
			bar.style.width = `${pct}%`;
			track.appendChild(bar);
			wrap.appendChild(track);
			wrap.appendChild(el("span", "pipe-target-pct", `${progress.pct}%`));
			return wrap;
		}

		function openStageList(column) {
			const list = (column && column.list) || {};
			if (!list.doctype) return;
			openList(list.doctype, list.filters || {});
		}

		function orderTimeline(rows) {
			const list = el("div", "timeline");
			if (!rows.length) {
				const empty = el("div", "d360-empty");
				empty.appendChild(el("p", "hint", __("No order is on the pipeline yet.")));
				empty.appendChild(pill(__("+ New"), "target", () => openNew("Sales Order", { customer: selectedDistributor(), company: selectedCompany() })));
				list.appendChild(empty);
				return list;
			}
			rows.slice(0, 24).forEach((row) => {
				const line = el("div", `order-line is-clickable stage-${row.colour || "slate"}`);
				if (row.doctype && row.name) line.addEventListener("click", () => openForm(row.doctype, row.name));
				const copy = el("div");
				const title = el("a", "who", row.title || row.name || row.text || "");
				if (row.doctype && row.name) {
					title.href = docHref(row.doctype, row.name);
					title.addEventListener("click", (event) => {
						event.preventDefault();
						event.stopPropagation();
						openForm(row.doctype, row.name);
					});
				}
				copy.appendChild(title);
				const bits = [row.text || "", prettyDate(row.date)];
				if (row.amount != null) bits.push(moneyText(row.amount));
				copy.appendChild(el("div", "meta", bits.filter(Boolean).join(" · ")));
				line.appendChild(copy);
				list.appendChild(line);
			});
			return list;
		}

		function openDispatch(sources) {
			const rows = (sources || []).filter((row) => row && row.name && row.doctype);
			if (!rows.length) {
				show(__("Submit a sales order or invoice first. Dispatch does not submit it for you."), true);
				return;
			}
			if (!window.frappe || !frappe.ui || !frappe.ui.Dialog) {
				sendDispatch(rows[0], {});
				return;
			}
			const choices = rows.map((row) => `${row.doctype}::${row.name}`);
			const dialog = new frappe.ui.Dialog({
				title: __("Dispatch"),
				fields: [
					{
						fieldname: "source",
						fieldtype: "Select",
						label: __("Order"),
						options: choices.join("\n"),
						default: choices[0],
						read_only: rows.length === 1 ? 1 : 0,
					},
					{ fieldname: "dispatch_date", fieldtype: "Date", label: __("Dispatch Date"), default: frappe.datetime.get_today() },
					{ fieldname: "dispatch_time", fieldtype: "Time", label: __("Dispatch Time") },
					{ fieldname: "vehicle_no", fieldtype: "Data", label: __("Vehicle No") },
					{ fieldname: "transporter", fieldtype: "Data", label: __("Transporter") },
					{ fieldname: "driver_name", fieldtype: "Data", label: __("Driver Name") },
					{ fieldname: "driver_phone", fieldtype: "Data", label: __("Driver Phone") },
					{ fieldname: "lr_no", fieldtype: "Data", label: __("LR No") },
					{ fieldname: "eway_bill_no", fieldtype: "Data", label: __("e-Way Bill No") },
					{ fieldname: "no_of_boxes", fieldtype: "Int", label: __("No. of Boxes") },
					{ fieldname: "weight", fieldtype: "Float", label: __("Weight (kg)") },
					{ fieldname: "dispatch_remarks", fieldtype: "Small Text", label: __("Remarks") },
				],
				primary_action_label: __("Create draft"),
				primary_action(values) {
					const picked = rows.find((row) => `${row.doctype}::${row.name}` === values.source) || rows[0];
					dialog.hide();
					sendDispatch(picked, values);
				},
			});
			dialog.show();
		}

		function sendDispatch(source, values) {
			frappe
				.call({
					method: "melliflous_branding.pipeline_records.make_dispatch_note",
					args: {
						source_doctype: source.doctype,
						source_name: source.name,
						details: JSON.stringify(values || {}),
					},
				})
				.then((response) => {
					const created = response.message || {};
					show(__("Draft delivery note {0}. Submit it when the vehicle leaves.", [created.name || ""]));
					if (created.name) frappe.set_route("Form", "Delivery Note", created.name);
				})
				.catch((error) => show(errorText(error), true));
		}

		function loadAll() {
			viewMode = "all";
			bookMode = true;
			paintChrome();
			const current = ++requestId;
			body.replaceChildren();
			body.appendChild(el("p", "", __("Loading…")));
			note.hidden = true;
			frappe
				.call({
					method: `${API}.distributor_mis`,
					args: {
						company: selectedCompany(),
						activity: filters.activity,
						search: filters.search,
						territory: filters.territory,
						account_manager: filters.account_manager,
						sales_person: filters.sales_person,
						rag: filters.rag,
						billing: filters.billing,
						division: filters.division,
					},
				})
				.then((response) => {
					if (current !== requestId) return;
					misPayload = response.message || {};
					drawMis(misPayload);
				})
				.catch((error) => {
					if (current !== requestId) return;
					body.replaceChildren();
					show(errorText(error), true);
					body.appendChild(el("p", "", __("The distributor book could not be loaded.")));
				});
		}

		function drawMis(data) {
			paintChrome();
			body.replaceChildren();
			const switchRow = el("div", "btn-row");
			switchRow.appendChild(pill(__("Pipeline"), "stock", () => showAll()));
			body.appendChild(switchRow);
			const summary = data.summary || {};
			const currency = data.currency;
			const company = selectedCompany();
			const month = [monthStart(), todayText()];
			const grid = el("div", "kpi-grid");
			const counts = el("div", "detail");
			counts.appendChild(
				subTap(__("{0} active", [String(summary.active || 0)]), () =>
					openList("Distributor Profile", { name: ["in", profileNames(summary.active_customers)], is_active: 1 })
				)
			);
			counts.appendChild(
				subTap(__("{0} inactive", [String(summary.inactive || 0)]), () =>
					openList("Distributor Profile", { name: ["in", profileNames(summary.inactive_customers)], is_active: 0 })
				)
			);
			grid.appendChild(
				kpiCard("counters", __("Distributors"), String(summary.distributors || 0), "neutral", counts, () =>
					openList("Distributor Profile", { name: ["in", profileNames(summary.customers)] })
				)
			);
			const primary = kpiCard(
				"primary",
				__("Primary MTD"),
				`${moneyText(summary.primary_mtd, currency)} / ${moneyText(summary.target, currency)}`,
				summary.achievement_tone || "neutral",
				summary.achievement_pct == null ? __("No targets set") : `${summary.achievement_pct}%`,
				() => {
					if (!summary.target) openList("Customer Primary Target", company ? { company } : {});
					else openList("Sales Invoice", { company, docstatus: 1, posting_date: ["Between", month] });
				}
			);
			if (summary.target) primary.appendChild(progress(summary.achievement_pct, summary.achievement_tone));
			grid.appendChild(primary);
			grid.appendChild(
				kpiCard("money", __("Outstanding"), moneyText(summary.outstanding, currency), Number(summary.overdue) > 0 ? "red" : "green", "", () =>
					openList("Sales Invoice", { company, docstatus: 1, outstanding_amount: [">", 0] })
				)
			);
			grid.appendChild(
				kpiCard("money", __("Overdue"), moneyText(summary.overdue, currency), Number(summary.overdue) > 0 ? "red" : "green", "", () =>
					openList("Sales Invoice", { company, docstatus: 1, outstanding_amount: [">", 0], due_date: ["<", todayText()] })
				)
			);
			grid.appendChild(
				kpiCard(
					"billing",
					__("Not billed in 30+ days"),
					String(summary.not_billed_30 || 0),
					Number(summary.not_billed_30) > 0 ? "red" : "green",
					"",
					() => openList("Distributor Profile", { name: ["in", profileNames(summary.stale_customers)] })
				)
			);
			grid.appendChild(
				kpiCard("visit", __("Visits this month"), String(summary.visits_mtd || 0), summary.visits_mtd ? "green" : "neutral", "", () =>
					openList("Distributor Visit", { visit_date: ["Between", month] })
				)
			);
			grid.appendChild(
				kpiCard("quote", __("Open quotations"), moneyText(summary.open_quotations, currency), "amber", "", () =>
					openList("Quotation", { company, status: "Open" })
				)
			);
			grid.appendChild(
				kpiCard("primary", __("Collections MTD"), moneyText(summary.collections_mtd, currency), "green", "", () =>
					openList("Payment Entry", { company, docstatus: 1, payment_type: "Receive", posting_date: ["Between", month] })
				)
			);
			body.appendChild(grid);
			body.appendChild(
				el(
					"p",
					"hint",
					__(
						"Primary and collections count submitted documents only. Draft invoices are excluded. Achievement is green from 90%, amber from 60%, and red below that. A last bill older than 30 days is red."
					)
				)
			);
			body.appendChild(misTable(sortedRows(data.rows || []), currency));
		}

		function sortedRows(rows) {
			const copy = rows.slice();
			copy.sort((left, right) => compareMis(left, right, sortKey) * sortDir);
			return copy;
		}

		function compareMis(left, right, key) {
			const a = misSortValue(left, key);
			const b = misSortValue(right, key);
			if (a == null && b == null) return 0;
			if (a == null) return 1;
			if (b == null) return -1;
			if (typeof a === "number" && typeof b === "number") return a - b;
			return String(a).localeCompare(String(b));
		}

		function misSortValue(row, key) {
			if (key === "target" || key === "achievement_pct" || key === "days_since_billing") {
				return row[key] == null || row[key] === "" ? null : Number(row[key]);
			}
			if (key === "primary_mtd" || key === "outstanding" || key === "overdue" || key === "open_quotations" || key === "recommended") {
				return Number(row[key]) || 0;
			}
			return row[key] || "";
		}

		function misTable(rows, currency) {
			const wrap = el("div", "table-wrap");
			if (!rows.length) {
				wrap.appendChild(el("p", "hint", __("No distributors match these filters.")));
				return wrap;
			}
			const table = el("table", "mis-table");
			const head = el("tr");
			const selectAll = el("input");
			selectAll.type = "checkbox";
			selectAll.addEventListener("click", (event) => event.stopPropagation());
			selectAll.checked = rows.length > 0 && rows.every((row) => picked.has(row.distributor));
			selectAll.addEventListener("change", () => {
				rows.forEach((row) => {
					if (selectAll.checked) picked.add(row.distributor);
					else picked.delete(row.distributor);
				});
				drawMis(misPayload);
			});
			const selectCell = el("th");
			selectCell.appendChild(selectAll);
			head.appendChild(selectCell);
			const columns = [
				["name", __("Distributor")],
				["status", __("Status")],
				["billing_status", __("Billing")],
				["primary_mtd", __("MTD primary")],
				["target", __("Target")],
				["recommended", __("Recommended")],
				["source", __("Source")],
				["achievement_pct", __("Achievement")],
				["days_since_billing", __("Last billing")],
				["outstanding", __("Outstanding")],
				["overdue", __("Overdue")],
				["last_visit", __("Last visit")],
				["next_visit_due", __("Next visit due")],
				["open_quotations", __("Open quotations")],
				["spark", __("6 months")],
			];
			columns.forEach((column) => {
				const cell = el("th", column[0] === "spark" || column[0] === "source" ? "" : "sortable", headerLabel(column));
				if (column[0] !== "spark" && column[0] !== "source") {
					cell.addEventListener("click", () => {
						if (sortKey === column[0]) sortDir = -sortDir;
						else {
							sortKey = column[0];
							sortDir = 1;
						}
						drawMis(misPayload);
					});
				}
				head.appendChild(cell);
			});
			if (canSetTargets()) head.appendChild(el("th", "", __("Target")));
			table.appendChild(head);
			rows.forEach((row) => table.appendChild(misRow(row, currency)));
			wrap.appendChild(table);
			return wrap;
		}

		function headerLabel(column) {
			if (sortKey !== column[0]) return column[1];
			return `${column[1]} ${sortDir > 0 ? "↑" : "↓"}`;
		}

		function misRow(row, currency) {
			const tr = el("tr", "mis-row");
			tr.addEventListener("click", () => openDistributor(row));
			const checkCell = el("td");
			const box = el("input");
			box.type = "checkbox";
			box.checked = picked.has(row.distributor);
			box.addEventListener("click", (event) => event.stopPropagation());
			box.addEventListener("change", () => {
				if (box.checked) picked.add(row.distributor);
				else picked.delete(row.distributor);
			});
			checkCell.appendChild(box);
			tr.appendChild(checkCell);
			tr.appendChild(el("td", "", row.name || row.distributor));
			const status = el("span", row.active ? "status-chip is-on" : "status-chip is-off", row.status || "");
			status.title = row.rule || "";
			const statusCell = el("td");
			statusCell.appendChild(status);
			tr.appendChild(statusCell);
			tr.appendChild(billingStatusCell(row));
			tr.appendChild(el("td", "", moneyText(row.primary_mtd, currency)));
			tr.appendChild(el("td", "", row.target == null ? "—" : moneyText(row.target, currency)));
			const recommendedCell = el("td", "", moneyText(row.recommended, currency));
			recommendedCell.title = row.recommendation_basis || "";
			tr.appendChild(recommendedCell);
			tr.appendChild(sourceCell(row.target_source));
			const ragCell = el("td");
			const ragText = row.achievement_pct == null ? "—" : `${row.achievement_pct}%`;
			ragCell.appendChild(el("span", `rag tone-${row.rag || "neutral"}`, ragText));
			tr.appendChild(ragCell);
			tr.appendChild(lastBillingCell(row));
			tr.appendChild(el("td", "", moneyText(row.outstanding, currency)));
			const overdueCell = el("td", Number(row.overdue) > 0 ? "cell-red" : "", moneyText(row.overdue, currency));
			tr.appendChild(overdueCell);
			tr.appendChild(el("td", "", row.last_visit ? prettyDate(row.last_visit) : "—"));
			tr.appendChild(el("td", "", row.next_visit_due ? prettyDate(row.next_visit_due) : "—"));
			tr.appendChild(el("td", "", moneyText(row.open_quotations, currency)));
			const sparkCell = el("td");
			sparkCell.appendChild(miniSpark(row.sparkline || []));
			tr.appendChild(sparkCell);
			if (canSetTargets()) {
				const action = el("td");
				const button = pill(__("Set Target"), "target", (event) => {
					event.stopPropagation();
					openSetTarget(row);
				});
				action.appendChild(button);
				tr.appendChild(action);
			}
			return tr;
		}

		function billingStatusCell(row) {
			const cell = el("td");
			const status = row.billing_status || "Active";
			if (status === "Blocked" || status === "Blacklisted") {
				const pillNode = el("span", "qpill tone-red", status);
				pillNode.title = row.block_reason || "";
				cell.appendChild(pillNode);
			} else {
				cell.textContent = __("Active");
			}
			return cell;
		}

		function itemSort(left, right) {
			const a = itemSortKey === "item" ? left.item_name || left.item || "" : Number(left.amount) || 0;
			const b = itemSortKey === "item" ? right.item_name || right.item || "" : Number(right.amount) || 0;
			if (typeof a === "number" && typeof b === "number") return (a - b) * itemSortDir;
			return String(a).localeCompare(String(b)) * itemSortDir;
		}

		function sourceCell(source) {
			const cell = el("td");
			if (!source) {
				cell.textContent = "—";
				return cell;
			}
			const tone = source === "Manual" ? "blue" : "green";
			cell.appendChild(el("span", `qpill tone-${tone}`, source));
			return cell;
		}

		function lastBillingCell(row) {
			let text = __("Never");
			if (row.last_billing) {
				text = `${prettyDate(row.last_billing)} · ${row.days_since_billing}d`;
			}
			return el("td", row.billing_stale ? "cell-red" : "", text);
		}

		function miniSpark(values) {
			const wrap = el("div", "mini-spark");
			const max = Math.max(1, ...values.map((value) => Math.abs(Number(value) || 0)));
			values.forEach((value) => {
				const bar = el("span");
				const height = Math.max(4, (Math.abs(Number(value) || 0) / max) * 28);
				bar.style.height = `${height}px`;
				wrap.appendChild(bar);
			});
			return wrap;
		}

		function openDistributor(row) {
			viewMode = "one";
			rememberView("");
			silence = true;
			if (distributorControl.set_value) distributorControl.set_value(row.distributor);
			window.setTimeout(() => {
				silence = false;
				load();
			}, 0);
		}

		function openSetTarget(row) {
			const customer = row && (row.distributor || row.customer);
			if (!customer) {
				show(__("Pick a distributor first."), true);
				return;
			}
			if (!window.frappe || !frappe.ui || !frappe.ui.Dialog) {
				show(__("The target dialog is not available on this desk."), true);
				return;
			}
			const basis =
				row.recommendation_basis ||
				(row.recommendation && row.recommendation.basis) ||
				(row.signals && row.signals.recommendation_basis) ||
				"";
			const dialog = new frappe.ui.Dialog({
				title: __("Set Target"),
				fields: [
					{
						fieldname: "mode",
						fieldtype: "Select",
						label: __("Choice"),
						options: "Use recommended\nEnter manually",
						default: row.target_source === "Manual" ? "Enter manually" : "Use recommended",
						reqd: 1,
					},
					{
						fieldname: "basis",
						fieldtype: "Small Text",
						label: __("Why this recommendation"),
						read_only: 1,
						default: basis,
					},
					{
						fieldname: "amount",
						fieldtype: "Currency",
						label: __("Amount"),
						depends_on: "eval:doc.mode=='Enter manually'",
						default: row.target || (row.signals && row.signals.target_amount) || "",
					},
					{
						fieldname: "target_month",
						fieldtype: "Date",
						label: __("Month"),
						reqd: 1,
						default: row.target_month || frappe.datetime.month_start(),
					},
					{
						fieldname: "note",
						fieldtype: "Small Text",
						label: __("Note"),
						description: __(
							"Optional. Saving updates this month's target and keeps earlier months. Each change stays on the target."
						),
					},
				],
				primary_action_label: __("Set Target"),
				primary_action(values) {
					dialog.disable_primary_action();
					frappe
						.call({
							method: `${API}.set_distributor_target`,
							args: {
								customer: customer,
								company: row.company || selectedCompany(),
								source: values.mode === "Enter manually" ? "Manual" : "Recommended",
								amount: values.amount,
								target_month: values.target_month,
								note: values.note || "",
							},
						})
						.then((response) => {
							dialog.hide();
							const saved = response.message || {};
							show(
								__("Target {0} set to {1}.", [
									saved.name || "",
									moneyText(saved.target_amount, saved.currency || (row && row.currency)),
								])
							);
							load();
						})
						.catch((error) => {
							dialog.enable_primary_action();
							show(errorText(error), true);
						});
				},
			});
			dialog.show();
		}

		function applyRecommended() {
			const names = Array.from(picked);
			if (!names.length) {
				show(__("Select at least one distributor."), true);
				return;
			}
			if (!window.confirm(__("Apply the recommended target to {0} distributors for this month?", [String(names.length)]))) {
				return;
			}
			frappe
				.call({
					method: `${API}.apply_recommended_targets`,
					args: {
						customers: JSON.stringify(names),
						company: selectedCompany(),
						target_month: frappe.datetime.month_start(),
					},
				})
				.then((response) => {
					const saved = response.message || {};
					const applied = (saved.applied || []).length;
					const skipped = (saved.skipped || []).length;
					show(__("Applied the recommended target to {0}. Skipped {1}.", [String(applied), String(skipped)]));
					picked.clear();
					loadAll();
				})
				.catch((error) => show(errorText(error), true));
		}

		function exportDistributors(data) {
			const rows = sortedRows((data && data.rows) || []);
			const header = [
				"Distributor",
				"Status",
				"Rule",
				"MTD primary",
				"Target",
				"Recommended",
				"Source",
				"Achievement %",
				"Last billing",
				"Days since billing",
				"Outstanding",
				"Overdue",
				"Last visit",
				"Next visit due",
				"Open quotations",
				"Basis",
			];
			const lines = [header.map(csvEscape).join(",")];
			rows.forEach((row) => {
				lines.push(
					[
						row.name,
						row.status,
						row.rule,
						row.primary_mtd,
						row.target,
						row.recommended,
						row.target_source,
						row.achievement_pct,
						row.last_billing,
						row.days_since_billing,
						row.outstanding,
						row.overdue,
						row.last_visit,
						row.next_visit_due,
						row.open_quotations,
						row.recommendation_basis,
					]
						.map(csvEscape)
						.join(",")
				);
			});
			const blob = new Blob([`\uFEFF${lines.join("\n")}`], { type: "text/csv;charset=utf-8" });
			const link = el("a");
			link.href = URL.createObjectURL(blob);
			link.download = "distributors.csv";
			link.click();
		}

		function csvEscape(value) {
			const text = value == null ? "" : String(value);
			if (/[",\n]/.test(text)) return `"${text.replace(/"/g, '""')}"`;
			return text;
		}

		const options = frappe.route_options || {};
		const openedAll = pageQuery().get("view") === "all" || options.view === "all";
		silence = true;
		if (options.company) companyControl.set_value(options.company);
		else companyControl.set_value(bootCompany || (frappe.defaults.get_user_default && frappe.defaults.get_user_default("company")) || "");
		if (!openedAll && options.distributor) distributorControl.set_value(options.distributor);
		if (frappe.route_options) {
			delete frappe.route_options.distributor;
			delete frappe.route_options.company;
			delete frappe.route_options.view;
		}
		if (!selectedDistributor()) loadPipeline();
		window.setTimeout(() => {
			silence = false;
		}, 300);
		window.melliflousDistributor360Reload = function () {
			if (viewMode === "one" && selectedDistributor()) load();
			else if (viewMode === "tasks") loadTaskBoard();
			else if (bookMode) loadAll();
			else loadPipeline();
		};
	}

	let openedOnce = false;
	frappe.pages["distributor-360"].on_page_show = function () {
		if (!openedOnce) {
			openedOnce = true;
			return;
		}
		if (window.melliflousDistributor360Reload) window.melliflousDistributor360Reload();
	};

	if (window.frappe && frappe.realtime && !window.melliflousPaymentListen) {
		window.melliflousPaymentListen = true;
		frappe.realtime.on("hisab_payment", () => {
			if (window.melliflousDistributorPipelineReload) window.melliflousDistributorPipelineReload();
			if (window.melliflousDistributor360Reload) window.melliflousDistributor360Reload();
		});
	}

	frappe.pages["distributor-360"].on_page_load = function (wrapper) {
		wrapper.classList.add("distributor-360-page");
		installStyles();
		try {
			const page = frappe.ui.make_app_page({
				parent: wrapper,
				title: __("Distributor 360"),
				single_column: true,
			});
			render(page, wrapper);
		} catch (error) {
			const host =
				wrapper.querySelector(".layout-main-section") ||
				wrapper.querySelector(".page-content") ||
				wrapper;
			const box = el("div", "melliflous-quick melliflous-360");
			box.appendChild(el("div", "banner is-error", errorText(error)));
			box.appendChild(el("p", "", __("The distributor could not be loaded.")));
			host.appendChild(box);
		}
	};
})();
