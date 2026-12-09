frappe.pages['accounts-dashboard'].on_page_load = function (wrapper) {

	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: 'Accounts Dashboard',
		single_column: true
	});

	// =====================================================================
	// STYLES
	// Every colour that is not a chart series comes from the desk's own CSS
	// variables, so the page reads correctly in both light and dark themes.
	// Chart series colours are a validated colour-blind-safe pair (blue /
	// orange) plus a one-hue blue ramp for ageing.
	// =====================================================================
	if ($('#acd-styles').length === 0) {
		$(`<style id="acd-styles">
		.acd { --acd-gap:14px; --acd-blue:#257de0; --acd-orange:#f47230;
			--acd-good:var(--green-600,#16a34a); --acd-bad:var(--red-600,#dc2626);
			--acd-age-1:#84b9f3; --acd-age-2:#338ced; --acd-age-3:#2370cd; --acd-age-4:#1757ac; --acd-age-5:#0e3d7e;
			--acd-card:var(--card-bg); --acd-line:var(--border-color); --acd-hover:var(--subtle-fg, var(--control-bg));
			--acd-track:var(--control-bg); --acd-feat:6%; --acd-shadow:0 1px 2px rgba(0,0,0,.08);
			font-variant-numeric:tabular-nums; padding-bottom:40px; }
		.acd * { box-sizing:border-box; }
		.acd .num { font-variant-numeric:tabular-nums; white-space:nowrap; }

		/* ---- toolbar ---- */
		.acd-toolbar { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:10px; margin:4px 0 16px; }
		.acd-seg { display:inline-flex; background:var(--control-bg); border-radius:var(--border-radius-md,8px); padding:3px; gap:2px; }
		.acd-seg button { border:0; background:transparent; color:var(--text-muted); font-size:12.5px; font-weight:500; padding:5px 12px; border-radius:6px; cursor:pointer; }
		.acd-seg button:hover { color:var(--text-color); }
		.acd-seg button.active { background:var(--acd-card); color:var(--heading-color,var(--text-color)); box-shadow:var(--acd-shadow); font-weight:600; }
		.acd-seg button:focus-visible { outline:2px solid var(--primary); outline-offset:1px; }
		.acd-status { font-size:12px; color:var(--text-muted); display:flex; align-items:center; gap:8px; }
		.acd-status .dot { width:7px; height:7px; border-radius:50%; background:var(--acd-good); display:inline-block; }
		.acd-status.loading .dot { background:var(--text-muted); animation:acd-pulse 1s ease-in-out infinite; }
		@keyframes acd-pulse { 50% { opacity:.3; } }

		/* ---- section header ---- */
		.acd-sec { display:flex; align-items:baseline; justify-content:space-between; gap:12px; margin:28px 0 10px; }
		.acd-sec h3 { font-size:15px; font-weight:600; margin:0; color:var(--heading-color,var(--text-color)); }
		.acd-sec .sub { font-size:12px; color:var(--text-muted); }

		/* ---- grid ---- */
		.acd-grid { display:grid; gap:var(--acd-gap); }
		.acd-g6 { grid-template-columns:repeat(6, minmax(0,1fr)); }
		.acd-g4 { grid-template-columns:repeat(4, minmax(0,1fr)); }
		.acd-g3 { grid-template-columns:repeat(3, minmax(0,1fr)); }
		.acd-g2 { grid-template-columns:repeat(2, minmax(0,1fr)); }
		.acd-g21 { grid-template-columns:2fr 1fr; }
		@media (max-width:1280px){ .acd-g6 { grid-template-columns:repeat(3, minmax(0,1fr)); } }
		@media (max-width:991px){ .acd-g4, .acd-g3 { grid-template-columns:repeat(2, minmax(0,1fr)); } .acd-g21 { grid-template-columns:1fr; } }
		@media (max-width:767px){ .acd-g6, .acd-g2 { grid-template-columns:repeat(2, minmax(0,1fr)); } .acd-g2.stack { grid-template-columns:1fr; } }
		@media (max-width:520px){ .acd-g6, .acd-g4, .acd-g3, .acd-g2 { grid-template-columns:1fr; } }

		/* ---- card ---- */
		.acd-card { background:var(--acd-card); border:1px solid var(--acd-line); border-radius:var(--border-radius-lg,12px); min-width:0; display:flex; flex-direction:column; }
		.acd-card-h { display:flex; align-items:flex-start; justify-content:space-between; gap:10px; padding:14px 16px 0; }
		.acd-card-h h4 { font-size:13px; font-weight:600; margin:0; color:var(--heading-color,var(--text-color)); }
		.acd-card-h .sub { font-size:11.5px; color:var(--text-muted); margin-top:2px; }
		.acd-link { font-size:12px; color:var(--text-muted); cursor:pointer; white-space:nowrap; text-decoration:none; }
		.acd-link:hover { color:var(--primary); text-decoration:none; }
		.acd-card-b { padding:12px 16px 14px; flex:1; }

		/* ---- KPI tile ---- */
		.acd-kpi { padding:14px 16px 12px; cursor:pointer; transition:border-color .15s; position:relative; }
		.acd-kpi:hover { border-color:var(--gray-400,#c0c6cc); }
		.acd-kpi:focus-visible { outline:2px solid var(--primary); outline-offset:2px; }
		.acd-kpi .l { font-size:12px; color:var(--text-muted); font-weight:500; display:flex; justify-content:space-between; gap:6px; }
		.acd-kpi .v { font-size:22px; font-weight:600; color:var(--heading-color,var(--text-color)); margin-top:4px; line-height:1.2; letter-spacing:-.01em; }
		.acd-kpi .s { font-size:11.5px; color:var(--text-muted); margin-top:4px; min-height:16px; }
		.acd-kpi .spark { display:block; margin-top:8px; width:100%; height:28px; }
		.acd-delta { font-weight:600; }
		.acd-delta.up { color:var(--acd-good); }
		.acd-delta.down { color:var(--acd-bad); }
		.acd-delta.flat { color:var(--text-muted); }
		.acd-neg { color:var(--acd-bad) !important; }

		/* ---- attention strip ---- */
		.acd-attn { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:4px; }
		.acd-attn .chip { display:inline-flex; align-items:center; gap:8px; font-size:12.5px; padding:6px 12px; border-radius:999px; border:1px solid var(--acd-line); background:var(--acd-card); color:var(--text-color); }
		.acd-attn .chip .ic { font-size:12px; }
		.acd-attn .chip b { font-weight:600; }
		.acd-attn .chip.crit { border-color:color-mix(in srgb, var(--acd-bad) 45%, transparent); background:color-mix(in srgb, var(--acd-bad) 7%, var(--acd-card)); }

		/* ---- rows & share bars ---- */
		.acd-total { font-size:22px; font-weight:600; color:var(--heading-color,var(--text-color)); }
		.acd-total-l { font-size:12px; color:var(--text-muted); }
		.acd-rows { margin-top:10px; }
		.acd-row { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:4px 12px; padding:8px 0; border-top:1px solid var(--acd-line); font-size:13px; align-items:center; }
		.acd-row:first-child { border-top:0; }
		.acd-row .n { color:var(--text-color); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
		.acd-row .n small { color:var(--text-muted); font-size:11.5px; margin-left:6px; }
		.acd-row .a { text-align:right; font-weight:600; color:var(--heading-color,var(--text-color)); }
		.acd-row .a small { display:block; font-weight:400; font-size:11px; color:var(--text-muted); }
		.acd-row.click { cursor:pointer; }
		.acd-row.click:hover .n { color:var(--primary); }
		.acd-bar { grid-column:1 / -1; height:4px; border-radius:2px; background:var(--acd-track); overflow:hidden; }
		.acd-bar i { display:block; height:100%; border-radius:2px; background:var(--acd-blue); }

		/* ---- table ---- */
		.acd-table { width:100%; border-collapse:collapse; font-size:13px; }
		.acd-table th { font-size:11.5px; font-weight:500; color:var(--text-muted); text-align:right; padding:0 0 8px; border-bottom:1px solid var(--acd-line); }
		.acd-table th:first-child, .acd-table td:first-child { text-align:left; }
		.acd-table td { padding:10px 0; border-bottom:1px solid var(--acd-line); text-align:right; color:var(--text-color); }
		.acd-table tr:last-child td { border-bottom:0; }
		.acd-table td.n { font-weight:500; }
		.acd-table td.n small { display:block; font-size:11px; color:var(--text-muted); font-weight:400; }
		.acd-table td.b { font-weight:600; color:var(--heading-color,var(--text-color)); }
		.acd-table tr.click { cursor:pointer; }
		.acd-table tr.click:hover td.n { color:var(--primary); }

		/* ---- ageing ---- */
		.acd-age { display:flex; height:12px; gap:2px; margin:14px 0 8px; border-radius:3px; overflow:hidden; }
		.acd-age i { display:block; height:100%; min-width:2px; }
		.acd-age-legend { display:grid; grid-template-columns:repeat(5, minmax(0,1fr)); gap:6px; font-size:11.5px; }
		.acd-age-legend .k { color:var(--text-muted); display:flex; align-items:center; gap:5px; }
		.acd-age-legend .k i { width:8px; height:8px; border-radius:2px; display:inline-block; }
		.acd-age-legend .v { font-weight:600; color:var(--heading-color,var(--text-color)); margin-top:1px; }
		.acd-note { font-size:11.5px; color:var(--text-muted); margin-top:10px; line-height:1.45; }

		/* ---- mini stats inside a card ---- */
		.acd-mini { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:10px; }
		.acd-mini .l { font-size:11.5px; color:var(--text-muted); }
		.acd-mini .v { font-size:16px; font-weight:600; color:var(--heading-color,var(--text-color)); margin-top:2px; }

		/* ---- charts ---- */
		.acd-chart { min-height:220px; }
		.acd-chart .chart-container .title { display:none; }
		.acd-chart text { fill:var(--text-muted) !important; }
		.acd-empty { font-size:12.5px; color:var(--text-muted); padding:24px 0; text-align:center; }
		/* ---- group filter on receivable / payable cards ---- */
		.acd-out-ctl { display:flex; align-items:center; gap:10px; flex-shrink:0; }
		.acd-gsel { font-size:12px; color:var(--text-color); background:var(--control-bg); border:1px solid var(--acd-line); border-radius:6px; padding:4px 24px 4px 8px; max-width:220px; cursor:pointer;
			appearance:none; background-image:linear-gradient(45deg,transparent 50%,var(--text-muted) 50%),linear-gradient(135deg,var(--text-muted) 50%,transparent 50%);
			background-position:calc(100% - 12px) 52%, calc(100% - 8px) 52%; background-size:4px 4px; background-repeat:no-repeat; }
		.acd-gsel:focus-visible { outline:2px solid var(--primary); outline-offset:1px; }
		.acd-gtag { font-size:11px; font-weight:600; color:var(--acd-blue); background:color-mix(in srgb, var(--acd-blue) 12%, transparent); border-radius:999px; padding:1px 8px; margin-left:6px; vertical-align:1px; }
		@media (max-width:560px){ .acd-out .acd-card-h { flex-direction:column; } }
		/* ---- statement panels (the old BDF Accounts cards) ---- */
		.acd-cards { display:flex; flex-direction:column; gap:var(--acd-gap); }
		.acd-sg { background:var(--acd-card); border:1px solid var(--acd-line); border-radius:var(--border-radius-lg,12px); overflow:hidden; min-width:0; display:flex; flex-direction:column; }
		.acd-sg-h { display:flex; align-items:baseline; justify-content:space-between; gap:12px; padding:12px 16px; border-bottom:1px solid var(--acd-line); }
		.acd-sg-h h4 { margin:0; font-size:13px; font-weight:600; color:var(--heading-color,var(--text-color)); letter-spacing:.01em; }
		.acd-sg-h .meta { font-size:12px; color:var(--text-muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
		.acd-sg-b { display:grid; gap:1px; background:var(--acd-line); flex:1; }
		.acd-sg-b.c4 { grid-template-columns:repeat(4, minmax(0,1fr)); }
		.acd-sg-b.c3 { grid-template-columns:repeat(3, minmax(0,1fr)); }
		.acd-sg-b.c1 { grid-template-columns:1fr; }
		.acd-sg-b.cash .feat { grid-row:span 2; }
		.acd-sg-row { display:grid; grid-template-columns:1fr; gap:var(--acd-gap); }
		.acd-cell { background:var(--acd-card); padding:14px 16px 13px; position:relative; cursor:pointer; min-width:0; transition:background .12s; display:flex; flex-direction:column; }
		.acd-cell:hover { background:var(--acd-hover); }
		.acd-cell:focus-visible { outline:2px solid var(--primary); outline-offset:-2px; }
		.acd-cell .cl { font-size:12px; color:var(--text-muted); font-weight:500; line-height:1.35; padding-right:14px; }
		.acd-cell .cv { font-size:20px; font-weight:600; color:var(--heading-color,var(--text-color)); margin-top:6px; line-height:1.2; letter-spacing:-.01em; }
		.acd-cell .cv .u { font-size:12px; font-weight:500; color:var(--text-muted); margin-left:5px; letter-spacing:0; }
		.acd-cell .cs { font-size:11.5px; color:var(--text-muted); margin-top:auto; padding-top:4px; display:flex; gap:6px; align-items:center; flex-wrap:wrap; }
		.acd-cell .go { position:absolute; top:11px; right:12px; font-size:16px; line-height:1; color:var(--text-muted); opacity:0; transition:opacity .12s; }
		.acd-cell:hover .go, .acd-cell:focus-visible .go { opacity:1; }
		.acd-cell.zero .cv { color:var(--text-muted); font-weight:500; }
		.acd-cell.feat { background:color-mix(in srgb, var(--acd-blue) var(--acd-feat), var(--acd-card)); justify-content:center; }
		.acd-cell.feat:hover { background:color-mix(in srgb, var(--acd-blue) calc(var(--acd-feat) + 4%), var(--acd-card)); }
		.acd-cell.feat .cv { font-size:28px; }
		.acd-cell.feat .cs { margin-top:6px; }
		.acd-cell .tag { font-size:10.5px; font-weight:600; padding:1px 7px; border-radius:999px; border:1px solid var(--acd-line); }
		.acd-cell .tag.bad { color:var(--acd-bad); border-color:color-mix(in srgb, var(--acd-bad) 40%, transparent); background:color-mix(in srgb, var(--acd-bad) 8%, transparent); }
				@media (max-width:860px){ .acd-sg-b.c4 { grid-template-columns:repeat(2, minmax(0,1fr)); } .acd-sg-b.cash .feat { grid-row:auto; grid-column:1 / -1; } }
		@media (max-width:560px){ .acd-sg-b.c4, .acd-sg-b.c3, .acd-sg-b.c1 { grid-template-columns:1fr; } .acd-sg-h { flex-direction:column; gap:2px; } }
		/* ---- dark theme: its own validated steps, not an automatic flip ----
		   Frappe paints page and cards the same #171717, so cards get a raised
		   surface; chart hues re-validated against it (blue/orange pass all
		   checks); status inks lifted for text contrast; ageing ramp runs
		   dim → bright so older debt is the most prominent. */
		[data-theme="dark"] .acd { --acd-blue:#4a9bf0; --acd-orange:#ec7a40;
			--acd-good:#4cc38a; --acd-bad:#f07070;
			--acd-age-1:#1f4f8a; --acd-age-2:#2a6bbd; --acd-age-3:#3d8eea; --acd-age-4:#78b3f3; --acd-age-5:#b4d6fa;
			--acd-card:#1e1e1e; --acd-line:#2e2e2e; --acd-hover:#262626; --acd-track:#2e2e2e;
			--acd-feat:14%; --acd-shadow:0 1px 2px rgba(0,0,0,.5); }
		[data-theme="dark"] .acd-sg, [data-theme="dark"] .acd-card { box-shadow:0 1px 0 rgba(255,255,255,.03) inset, 0 1px 3px rgba(0,0,0,.35); }
		[data-theme="dark"] .acd-sg-h { background:#212121; }
		[data-theme="dark"] .acd-seg { background:#1e1e1e; border:1px solid #2e2e2e; }
		[data-theme="dark"] .acd-seg button.active { background:#2e2e2e; color:#f8f8f8; }
		[data-theme="dark"] .acd-kpi:hover { border-color:#4a4a4a; }
		[data-theme="dark"] .acd-cell .cl, [data-theme="dark"] .acd-kpi .l { color:#a8a8a8; }
		[data-theme="dark"] .acd-cell.zero .cv { color:#6a6a6a; }
		[data-theme="dark"] .acd-cell .tag.bad { background:color-mix(in srgb, var(--acd-bad) 16%, transparent); }
		[data-theme="dark"] .acd-attn .chip.crit { background:color-mix(in srgb, var(--acd-bad) 14%, var(--acd-card)); }
		[data-theme="dark"] .acd-chart .frappe-chart .line-horizontal, [data-theme="dark"] .acd-chart .frappe-chart .line-vertical { stroke:#333 !important; }
		[data-theme="dark"] .acd-chart .graph-svg-tip { background:#262626; color:#f8f8f8; }
		
		</style>`).appendTo('head');
	}

	// =====================================================================
	// HELPERS
	// =====================================================================
	const esc = frappe.utils.escape_html;
	const N = (v) => Number(v) || 0;
	// Compact Indian currency: ₹1.23 Cr / ₹4.56 L / ₹78,900.
	function money(v) {
		v = N(v);
		const a = Math.abs(v), sign = v < 0 ? '−' : '';
		if (a >= 1e7) return `${sign}₹${(a / 1e7).toFixed(2)} Cr`;
		if (a >= 1e5) return `${sign}₹${(a / 1e5).toFixed(2)} L`;
		return `${sign}₹${Math.round(a).toLocaleString('en-IN')}`;
	}
	// Full value for the hover title.
	const full = (v) => `₹${N(v).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
	const pct = (part, whole) => (N(whole) > 0 ? Math.max(0, Math.min(100, (N(part) / N(whole)) * 100)) : 0);
	const fmt_date = (d) => (d ? frappe.datetime.str_to_user(d) : '');

	function delta(cur, prev, label, invert) {
		cur = N(cur); prev = N(prev);
		if (!prev && !cur) return `<span class="acd-delta flat">—</span> ${esc(label)}`;
		if (!prev) return `<span class="acd-delta flat">new</span> ${esc(label)}`;
		const ch = ((cur - prev) / Math.abs(prev)) * 100;
		const up = ch >= 0;
		const good = invert ? !up : up;
		const cls = Math.abs(ch) < 0.5 ? 'flat' : (good ? 'up' : 'down');
		return `<span class="acd-delta ${cls}">${up ? '▲' : '▼'} ${Math.abs(ch).toFixed(Math.abs(ch) < 10 ? 1 : 0)}%</span> ${esc(label)}`;
	}

	function sparkline(values, color) {
		values = (values || []).map(N);
		if (values.length < 2) return '';
		const w = 120, h = 28, pad = 2;
		const min = Math.min(...values, 0), max = Math.max(...values);
		const span = max - min || 1;
		const pts = values.map((v, i) => [
			pad + (i * (w - pad * 2)) / (values.length - 1),
			h - pad - ((v - min) / span) * (h - pad * 2)
		]);
		const d = pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
		const last = pts[pts.length - 1];
		return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true">
			<path d="${d}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
			<circle cx="${last[0].toFixed(1)}" cy="${last[1].toFixed(1)}" r="2.5" fill="${color}"/>
		</svg>`;
	}

	// Drill-down: open the ERPNext list / report that reproduces a figure.
	const nav = {
		list(doctype, opts) { frappe.route_options = opts || {}; frappe.set_route('List', doctype); },
		report(name, opts) { frappe.route_options = opts || {}; frappe.set_route('query-report', name); },
		form(doctype, name) { frappe.set_route('Form', doctype, name); },
	};

	// =====================================================================
	// FILTERS - company + date range in the page head; period presets as a
	// segmented control in the body. Editing a date by hand switches the
	// preset to "Custom".
	// =====================================================================
	let ready = false, reload_timer = null, request_seq = 0, applying = false, last = null;
	const reload_soon = () => { if (!ready) return; clearTimeout(reload_timer); reload_timer = setTimeout(() => load_data(), 250); };

	const company = page.add_field({
		label: 'Company', fieldtype: 'Link', options: 'Company',
		default: frappe.defaults.get_user_default('Company'),
		change() { reload_soon(); }
	});
	const from_date = page.add_field({ label: 'From', fieldtype: 'Date', change() { if (!applying) set_seg('custom'); reload_soon(); } });
	const to_date = page.add_field({ label: 'To', fieldtype: 'Date', change() { if (!applying) set_seg('custom'); reload_soon(); } });

	const PERIODS = [
		['today', 'Today'], ['yesterday', 'Yesterday'], ['week', 'This week'],
		['month', 'This month'], ['fy', 'This FY'], ['custom', 'Custom'],
	];

	function fy_start(today) {
		const fy = frappe.boot && frappe.boot.current_fiscal_year;
		if (fy && fy[1] && fy[1] <= today) return fy[1];
		const y = Number(today.slice(0, 4)), m = Number(today.slice(5, 7));
		return `${m >= 4 ? y : y - 1}-04-01`;
	}

	function apply_period(p) {
		if (p === 'custom') return;
		const today = frappe.datetime.get_today();
		let f = today, t = today;
		if (p === 'yesterday') f = t = frappe.datetime.add_days(today, -1);
		else if (p === 'week') f = moment().startOf('isoWeek').format('YYYY-MM-DD');
		else if (p === 'month') f = moment().startOf('month').format('YYYY-MM-DD');
		else if (p === 'fy') f = fy_start(today);
		applying = true;
		Promise.all([from_date.set_value(f), to_date.set_value(t)]).finally(() => { applying = false; });
	}

	// =====================================================================
	// LAYOUT
	// =====================================================================
	const $root = $(`<div class="acd"></div>`).appendTo(page.body);

	const $toolbar = $(`
		<div class="acd-toolbar">
			<div class="acd-seg" role="tablist" aria-label="Period">
				${PERIODS.map(([k, l]) => `<button type="button" data-p="${k}" role="tab">${l}</button>`).join('')}
			</div>
			<div class="acd-status"><span class="dot"></span><span class="txt">Loading…</span></div>
		</div>`).appendTo($root);
	const $status = $toolbar.find('.acd-status');

	function set_seg(p) {
		$toolbar.find('.acd-seg button').each(function () {
			const on = this.dataset.p === p;
			this.classList.toggle('active', on);
			this.setAttribute('aria-selected', on ? 'true' : 'false');
		});
	}
	$toolbar.on('click', '.acd-seg button', function () {
		const p = this.dataset.p;
		set_seg(p);
		apply_period(p);
		reload_soon();
	});

	// 0. Top row - the four headline cards of the old "BDF Accounts" dashboard.
	const $top = $(`<div class="acd-grid acd-g4" style="margin-bottom:16px"></div>`).appendTo($root);

	// 0b. Every remaining card of the old "BDF Accounts" dashboard, same names.
	const $cards = $(`<div class="acd-cards"></div>`).appendTo($root);

	const $attn = $(`<div class="acd-attn" style="margin-top:20px"></div>`).appendTo($root);

	const sec = (title, subId) => $(`<div class="acd-sec"><h3>${title}</h3><span class="sub" id="${subId || ''}"></span></div>`).appendTo($root);

	// 1. Headline
	sec('Today at a glance', 'acd-sub-range');
	const $kpis = $(`<div class="acd-grid acd-g6"></div>`).appendTo($root);

	// 2. Money in / money out
	sec('Money in & money out', 'acd-sub-moved');
	const $moved = $(`<div class="acd-grid acd-g3"></div>`).appendTo($root);

	// 3. Cash & bank position
	sec('Cash & bank', 'acd-sub-bank');
	const $bank = $(`<div class="acd-grid acd-g21"></div>`).appendTo($root);

	// 4. Sales
	sec('Sales & bills', 'acd-sub-sales');
	const $sales = $(`<div class="acd-grid acd-g21"></div>`).appendTo($root);

	// 5. Receivables & payables
	sec('Receivables & payables', 'acd-sub-out');
	const $out = $(`<div class="acd-grid acd-g2 stack"></div>`).appendTo($root);

	// 6. Trends
	sec('Trends', 'acd-sub-trend');
	const $trend = $(`
		<div class="acd-grid acd-g2 stack">
			${card_shell('Sales vs collections', 'Last 7 days, daily', '<div class="acd-chart" id="acd-ch-sc"></div>')}
			${card_shell('Net cash flow', 'Last 7 days — received minus paid', '<div class="acd-chart" id="acd-ch-cf"></div>')}
			${card_shell('Sales vs purchases', 'Last 12 months, net of tax', '<div class="acd-chart" id="acd-ch-12"></div>', 'Sales Register', 'sr12')}
			${card_shell('Customer receivable', 'Sundry Debtors closing balance, last 7 days', '<div class="acd-chart" id="acd-ch-ar"></div>', 'General Ledger', 'gl-ar')}
		</div>`).appendTo($root);

	// 7. Fiscal year
	sec('Fiscal year to date', 'acd-sub-fy');
	const $fy = $(`<div class="acd-grid acd-g21"></div>`).appendTo($root);

	// 8. Stock & assets
	sec('Stock & assets', 'acd-sub-stock');
	const $stock = $(`<div class="acd-grid acd-g21"></div>`).appendTo($root);

	function card_shell(title, sub, body, linkText, linkKey) {
		return `<div class="acd-card">
			<div class="acd-card-h">
				<div><h4>${esc(title)}</h4>${sub ? `<div class="sub">${sub}</div>` : ''}</div>
				${linkText ? `<a class="acd-link" data-go="${esc(linkKey)}">${esc(linkText)} →</a>` : ''}
			</div>
			<div class="acd-card-b">${body}</div>
		</div>`;
	}

	// =====================================================================
	// DRILL-DOWN ROUTING (one delegated handler for every clickable thing)
	// =====================================================================
	function range_opts(extra) {
		const o = { company: company.get_value() || undefined, posting_date: ['Between', [from_date.get_value(), to_date.get_value()]] };
		return Object.assign(o, extra || {});
	}
	function go(key) {
		const f = from_date.get_value(), t = to_date.get_value(), co = company.get_value();
		const [kind, arg, arg2] = String(key).split(':');
		switch (kind) {
			case 'sales': return nav.list('Sales Invoice', range_opts({ docstatus: 1 }));
			case 'returns': return nav.list('Sales Invoice', range_opts({ docstatus: 1, is_return: 1 }));
			case 'pinv': return nav.list('Purchase Invoice', range_opts({ docstatus: 1 }));
			case 'wh': return nav.list('Sales Invoice', range_opts({ docstatus: 1, set_warehouse: arg }));
			case 'recv': return nav.list('Payment Entry', range_opts({ docstatus: 1, payment_type: 'Receive' }));
			case 'pay': return nav.list('Payment Entry', range_opts({ docstatus: 1, payment_type: 'Pay' }));
			case 'mode': return nav.list('Payment Entry', range_opts({ docstatus: 1, mode_of_payment: arg }));
			case 'gl': return nav.report('General Ledger', { company: co, account: [arg], from_date: f, to_date: t, group_by: 'Group by Voucher (Consolidated)' });
			case 'gl-ar': return nav.report('General Ledger', { company: co, account: ['1111 - Sundry Debtors - BDF'], from_date: frappe.datetime.add_days(t, -6), to_date: t });
			case 'ar': return nav.report('Accounts Receivable Summary', { company: co, report_date: t, customer_group: arg || undefined });
			case 'ap': return nav.report('Accounts Payable Summary', { company: co, report_date: t, supplier_group: arg ? [arg] : undefined });
			case 'party': return nav.form(arg, arg2);
			case 'stock': return nav.report('Stock Balance', { company: co, from_date: t, to_date: t, warehouse: arg ? [arg] : undefined });
			case 'pl': return nav.report('Profit and Loss Statement', { company: co, filter_based_on: 'Date Range', period_start_date: (last && last.fy && last.fy.start) || f, period_end_date: t, periodicity: 'Monthly' });
			case 'vehicle': return nav.list('Vehicle', {});
			case 'bankpay': return nav.list('Payment Entry', range_opts({ docstatus: 1, payment_type: 'Pay', paid_from: arg }));
			case 'bankrecv': return nav.list('Payment Entry', range_opts({ docstatus: 1, payment_type: 'Receive', paid_to: arg }));
			case 'sr12': return nav.report('Sales Register', { company: co, from_date: moment(t).subtract(11, 'months').startOf('month').format('YYYY-MM-DD'), to_date: t });
			case 'fy': {
				const fs = (last && last.fy && last.fy.start) || f;
				const o = { company: co || undefined, docstatus: 1, posting_date: ['Between', [fs, t]] };
				if (arg === 'bills') return nav.list('Purchase Invoice', o);
				return nav.list('Payment Entry', Object.assign(o, { payment_type: arg === 'recv' ? 'Receive' : 'Pay' }));
			}
		}
	}
	$root.on('click', '[data-go]', function (e) { e.preventDefault(); go(this.dataset.go); });
	$root.on('keydown', '[data-go]', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(this.dataset.go); } });

	// =====================================================================
	// LOAD
	// refresh=1 (the Refresh button) forces a live recompute of the cached
	// balances / outstanding / stock / FY block; everything else reuses it.
	// =====================================================================
	function load_data(refresh) {
		const f = from_date.get_value(), t = to_date.get_value();
		if (!f || !t) return;
		if (f > t) { frappe.show_alert({ message: 'From date is after To date.', indicator: 'orange' }); return; }
		clearTimeout(reload_timer);
		const token = ++request_seq;
		$status.addClass('loading').find('.txt').text(refresh ? 'Recomputing balances…' : 'Loading…');
		frappe.call({
			method: 'dairy.dairy.page.accounts_dashboard.accounts_dashboard.get_dashboard_data',
			args: { from_date: f, to_date: t, company: company.get_value() || null, refresh: refresh ? 1 : 0 },
			callback: (r) => {
				if (token !== request_seq) return;
				last = (r && r.message) || {};
				render(last);
			},
			always: () => { if (token === request_seq) $status.removeClass('loading'); },
			error: () => { if (token === request_seq) $status.find('.txt').text('Could not load — try Refresh'); }
		});
	}
	page.set_primary_action(__('Refresh'), () => load_data(true), 'refresh');

	// =====================================================================
	// RENDER
	// =====================================================================
	function kpi({ label, value, raw, sub, go: key, spark, color, neg, hint }) {
		return `<div class="acd-card acd-kpi" tabindex="0" ${key ? `data-go="${esc(key)}"` : ''} title="${esc(hint || full(raw))}">
			<div class="l"><span>${esc(label)}</span></div>
			<div class="v num ${neg ? 'acd-neg' : ''}">${value}</div>
			<div class="s">${sub || '&nbsp;'}</div>
			${spark ? sparkline(spark, color || 'var(--acd-blue)') : ''}
		</div>`;
	}

	function render(d) {
		const f = d.from_date || from_date.get_value(), t = d.as_of || to_date.get_value();
		const one_day = f === t;
		const range_txt = one_day ? fmt_date(t) : `${fmt_date(f)} – ${fmt_date(t)}`;
		const prev = d.previous || {};
		const prev_lbl = one_day ? 'vs previous day' : 'vs previous period';

		// status line
		const when = d.computed_at ? moment(d.computed_at).fromNow() : '';
		$status.find('.txt').text(`${range_txt} · balances updated ${when || 'now'}`);

		$('#acd-sub-range').text(range_txt);
		$('#acd-sub-moved').text(range_txt);
		$('#acd-sub-bank').text(`movement in ${range_txt} · balances as of ${fmt_date(t)}`);
		$('#acd-sub-sales').text(range_txt);
		$('#acd-sub-out').text(`net party balances as of ${fmt_date(t)}`);
		$('#acd-sub-trend').text(`ending ${fmt_date(t)}`);
		$('#acd-sub-stock').text('current valuation');

		render_attention(d.alerts || []);

		// ---- 0. top row: FY totals + stock (old BDF Accounts cards) ----
		const fy0 = d.fy || {}, st0 = d.stock || {};
		const fy_txt = fy0.start ? `${fmt_date(fy0.start)} – ${fmt_date(fy0.end)}` : 'Fiscal year to date';
		$top.html(
			kpi({ label: 'Total Incoming Bills', value: money(fy0.incoming_bills), raw: fy0.incoming_bills, sub: `Purchase invoices · ${fy_txt}`, go: 'fy:bills' }) +
			kpi({ label: 'Total Incoming Payment', value: money(fy0.incoming_payment), raw: fy0.incoming_payment, sub: `Received · ${fy_txt}`, go: 'fy:recv' }) +
			kpi({ label: 'Total Outgoing Payment', value: money(fy0.outgoing_payment), raw: fy0.outgoing_payment, sub: `Paid · ${fy_txt}`, go: 'fy:pay' }) +
			kpi({ label: 'Total Stock Value', value: money(st0.total), raw: st0.total, sub: 'All warehouses · current', go: 'stock' })
		);
		render_bdf_cards(d, range_txt);

		// ---- 1. headline tiles ----
		const flow = d.flow || {}, tot = d.totals || {}, bal = d.balances || {}, tr = d.trend || {};
		const net = N(tot.received) - N(tot.paid);
		const paid_series = (tr.collection || []).map((c, i) => N(c) - N((tr.cashflow || [])[i]));
		$kpis.html(
			kpi({ label: 'Sales (net)', value: money(flow.outgoing_bill), raw: flow.outgoing_bill, sub: delta(flow.outgoing_bill, prev.sales, prev_lbl), go: 'sales', spark: tr.sales }) +
			kpi({ label: 'Collections', value: money(tot.received), raw: tot.received, sub: delta(tot.received, prev.received, prev_lbl), go: 'recv', spark: tr.collection }) +
			kpi({ label: 'Payments', value: money(tot.paid), raw: tot.paid, sub: delta(tot.paid, prev.paid, prev_lbl, true), go: 'pay', spark: paid_series, color: 'var(--acd-orange)' }) +
			kpi({ label: 'Net cash flow', value: money(net), raw: net, neg: net < 0, sub: 'Collections − payments', go: 'recv', spark: tr.cashflow }) +
			kpi({ label: 'Cash in hand (BCO)', value: money(bal.cash_in_hand_bco), raw: bal.cash_in_hand_bco, neg: N(bal.cash_in_hand_bco) < 0, sub: `GL balance · ${fmt_date(t)}`, go: 'gl:1153 - Cash In Hand BCO - BDF' }) +
			kpi({ label: 'ICICI OD 221255', value: money(bal.icici_od), raw: bal.icici_od, neg: N(bal.icici_od) < 0, sub: N(bal.icici_od) < 0 ? 'Overdrawn (utilised)' : 'In credit', go: 'gl:1123 - ICICI BANK OD 221255 - BDF' })
		);

		// ---- 2. money in / out ----
		const coll = d.collection_today || {}, pay = d.payment_today || {};
		const coll_rows = [['Franchise', coll.franchise], ['Distributor', coll.distributor], ['Others', coll.others]];
		const pay_rows = [['Vendor', pay.vendor], ['Milk', pay.milk], ['Salary', pay.salary]];
		const cash = d.cash || [];
		$moved.html(
			split_card('Collections by customer group', coll_rows, 'Received from customers', 'Payment Entries', 'recv') +
			split_card('Payments by type', pay_rows, 'Paid to suppliers & staff', 'Payment Entries', 'pay', 'var(--acd-orange)') +
			split_card('Cash collected by mode', cash.map((c) => [c.label, c.value, `mode:${modeName(c.label)}`]), 'Five cash modes combined', null, null, null, d.cash_total)
		);

		// ---- 3. cash & bank ----
		const banks = d.bank || [];
		const bank_rows = banks.map((b) => {
			const acc = b.label.includes('OD') ? '1123 - ICICI BANK OD 221255 - BDF' : '1124 - ICICI BANK CA 0325 - BDF';
			return `<tr class="click" data-go="gl:${esc(acc)}" tabindex="0">
				<td class="n">${esc(b.label)}<small>${esc(acc)}</small></td>
				<td class="num" title="${full(b.receive)}">${money(b.receive)}</td>
				<td class="num" title="${full(b.pay)}">${money(b.pay)}</td>
				<td class="num b ${N(b.balance) < 0 ? 'acd-neg' : ''}" title="${full(b.balance)}">${money(b.balance)}</td>
			</tr>`;
		}).join('');
		const cash_row = `<tr class="click" data-go="gl:1153 - Cash In Hand BCO - BDF" tabindex="0">
			<td class="n">Cash in Hand BCO<small>1153 - Cash In Hand BCO - BDF</small></td>
			<td class="num">—</td><td class="num">—</td>
			<td class="num b ${N(bal.cash_in_hand_bco) < 0 ? 'acd-neg' : ''}" title="${full(bal.cash_in_hand_bco)}">${money(bal.cash_in_hand_bco)}</td>
		</tr>`;
		const liquid = N(bal.cash_in_hand_bco) + N(bal.icici_ca);
		$bank.html(
			card_shell('Bank & cash accounts', 'Received and paid in the range; balance from the General Ledger',
				`<table class="acd-table"><thead><tr><th>Account</th><th>Received</th><th>Paid</th><th>Balance</th></tr></thead>
				<tbody>${bank_rows}${cash_row}</tbody></table>`) +
			card_shell('Liquidity', `as of ${fmt_date(t)}`,
				`<div class="acd-total-l">Cash + current account</div>
				 <div class="acd-total num ${liquid < 0 ? 'acd-neg' : ''}" title="${full(liquid)}">${money(liquid)}</div>
				 <div class="acd-rows">
					${row('Cash in Hand BCO', bal.cash_in_hand_bco)}
					${row('ICICI CA 0325', bal.icici_ca)}
					${row('ICICI OD 221255 (utilised)', -N(bal.icici_od) > 0 ? -N(bal.icici_od) : 0, null, 'overdraft drawn')}
				 </div>`)
		);

		// ---- 4. sales ----
		const whs = flow.warehouses || [];
		const wh_total = whs.reduce((a, w) => a + N(w.amount), 0);
		const bills = whs.reduce((a, w) => a + N(w.count), 0);
		const wh_codes = { 'Plant': 'Dispatch Cold Room - BDF', 'Depo': 'Depo Warehouse - BDF', 'Sanjay Market': 'BDF Warehouse - Sanjay Market - BDF' };
		$sales.html(
			card_shell('Sales by dispatch point', 'Invoiced amount (rounded total, incl. tax) and bills per warehouse', `
				<div class="acd-rows">
					${whs.map((w) => `
						<div class="acd-row click" data-go="wh:${esc(wh_codes[w.label] || '')}" tabindex="0">
							<div class="n">${esc(w.label)}<small>${N(w.count)} bill${N(w.count) === 1 ? '' : 's'}</small></div>
							<div class="a num" title="${full(w.amount)}">${money(w.amount)}<small>${pct(w.amount, wh_total).toFixed(0)}%</small></div>
							<div class="acd-bar"><i style="width:${pct(w.amount, wh_total)}%"></i></div>
						</div>`).join('')}
				</div>`, 'Sales Invoices', 'sales') +
			card_shell('Bills', range_txt, `
				<div class="acd-mini">
					<div data-go="sales" style="cursor:pointer"><div class="l">Sales bills</div><div class="v num">${bills}</div></div>
					<div data-go="returns" style="cursor:pointer"><div class="l">Sales returns</div><div class="v num">${N(flow.sales_return_count)}</div></div>
					<div data-go="pinv" style="cursor:pointer"><div class="l">Purchase bills</div><div class="v num">${N(flow.purchase_invoice_count)}</div></div>
				</div>
				<div class="acd-note">Sales (net) in the headline excludes tax and internal transfers; the dispatch-point split uses the rounded total including tax, as the old dashboard cards did.</div>`)
		);

		// ---- 5. receivables / payables ----
		$out.html(
			outstanding_card('ar', d.receivable || {}) +
			outstanding_card('ap', d.payable || {})
		);

		// ---- 6. trends ----
		render_trends(tr, d.monthly || {});

		// ---- 7. fiscal year ----
		const fy = d.fy || {}, pl = d.pl || {};
		$('#acd-sub-fy').text(fy.start ? `${fmt_date(fy.start)} – ${fmt_date(fy.end)}` : '');
		const margin = N(pl.income) ? (N(pl.net) / N(pl.income)) * 100 : 0;
		$fy.html(
			card_shell('Profit & loss', 'Income and expense accounts, from the General Ledger', `
				<div class="acd-mini">
					<div><div class="l">Income</div><div class="v num" title="${full(pl.income)}">${money(pl.income)}</div></div>
					<div><div class="l">Expenses</div><div class="v num" title="${full(pl.expense)}">${money(pl.expense)}</div></div>
					<div><div class="l">Net profit</div><div class="v num ${N(pl.net) < 0 ? 'acd-neg' : ''}" title="${full(pl.net)}">${money(pl.net)}</div></div>
				</div>
				<div class="acd-note">Net margin ${margin.toFixed(1)}% · monthly net profit below</div>
				<div class="acd-chart" id="acd-ch-pl" style="min-height:200px"></div>`, 'P&L Statement', 'pl') +
			card_shell('Cash & bills, year to date', '', `
				<div class="acd-rows">
					${row('Incoming payments', fy.incoming_payment, 'fy:recv', 'received')}
					${row('Outgoing payments', fy.outgoing_payment, 'fy:pay', 'paid')}
					${row('Incoming bills', fy.incoming_bills, 'fy:bills', 'purchase invoices, net')}
				</div>`)
		);
		render_pl_chart(pl.months || []);

		// ---- 8. stock ----
		const st = d.stock || {}, ws = d.warehouse_stock || [];
		const top = ws.slice(0, 10), rest = ws.slice(10);
		const rest_v = rest.reduce((a, w) => a + N(w.value), 0);
		const max_v = Math.max(...top.map((w) => N(w.value)), rest_v, 1);
		$stock.html(
			card_shell('Stock value by warehouse', `Top ${top.length} of ${ws.length} warehouses holding stock`, `
				<div class="acd-rows">
					${top.map((w) => `
						<div class="acd-row click" data-go="stock:${esc(w.warehouse)}" tabindex="0">
							<div class="n" title="${esc(w.warehouse)}">${esc(w.warehouse.replace(/ - BDF$/, ''))}</div>
							<div class="a num ${N(w.value) < 0 ? 'acd-neg' : ''}" title="${full(w.value)}">${money(w.value)}</div>
							<div class="acd-bar"><i style="width:${pct(Math.max(N(w.value), 0), max_v)}%"></i></div>
						</div>`).join('')}
					${rest.length ? `
						<div class="acd-row">
							<div class="n">Other ${rest.length} warehouses</div>
							<div class="a num" title="${full(rest_v)}">${money(rest_v)}</div>
							<div class="acd-bar"><i style="width:${pct(Math.max(rest_v, 0), max_v)}%; background:var(--gray-500,#98a1a9)"></i></div>
						</div>` : ''}
				</div>`, 'Stock Balance', 'stock') +
			card_shell('Inventory & fleet', '', `
				<div class="acd-total-l">Total stock value</div>
				<div class="acd-total num" title="${full(st.total)}">${money(st.total)}</div>
				<div class="acd-rows">
					${row('Audit warehouses (18)', st.audit, 'stock')}
					${row('Depo Warehouse', st.depo, 'stock:Depo Warehouse - BDF')}
					<div class="acd-row click" data-go="vehicle" tabindex="0"><div class="n">Vehicles on record</div><div class="a num">${N(d.vehicles)}</div></div>
				</div>`)
		);
	}

	// The old "BDF Accounts" Number Cards, grouped into four statement panels.
	// Each panel is one bordered surface; its cards sit in a grid split by
	// hairlines, so 28 numbers read as four tidy blocks instead of 28 boxes.
	// Range figures follow the period filter (the old cards were "today").
	function render_bdf_cards(d, range_txt) {
		const fl = d.flow || {}, bal = d.balances || {}, st = d.stock || {};
		const whc = {}; (fl.warehouses || []).forEach((w) => { whc[w.label] = w; });
		const cash = {}; (d.cash || []).forEach((c) => { cash[c.label] = c.value; });
		const bank = {}; (d.bank || []).forEach((b) => { bank[b.label.includes('OD') ? 'od' : 'ca'] = b; });
		const od = bank.od || {}, ca = bank.ca || {};
		const OD = '1123 - ICICI BANK OD 221255 - BDF', CA = '1124 - ICICI BANK CA 0325 - BDF', BCO = '1153 - Cash In Hand BCO - BDF';
		const asof = fmt_date(d.as_of);

		// One card. kind: 'amt' (rupees) or 'cnt' (a count, with a unit word).
		function cell({ label, v, sub, key, kind, unit, feat, tag }) {
			const n = N(v);
			const zero = Math.abs(n) < 0.005;
			const value = kind === 'cnt'
				? `${n.toLocaleString('en-IN')}<span class="u">${esc(unit || '')}</span>`
				: money(n);
			const title = kind === 'cnt' ? `${label}: ${n}` : `${label}: ${full(n)}`;
			return `<div class="acd-cell ${feat ? 'feat' : ''} ${zero ? 'zero' : ''}" tabindex="0" ${key ? `data-go="${esc(key)}"` : ''} title="${esc(title)}">
				<div class="cl">${esc(label)}</div>
				<div class="cv num ${n < 0 ? 'acd-neg' : ''}">${value}</div>
				<div class="cs">${tag ? `<span class="tag ${tag.cls || ''}">${esc(tag.text)}</span>` : ''}${esc(sub || '')}</div>
				<span class="go" aria-hidden="true">›</span>
			</div>`;
		}
		function panel(title, meta, cls, cells, link) {
			return `<section class="acd-sg">
				<header class="acd-sg-h">
					<h4>${esc(title)}</h4>
					<span class="meta">${esc(meta)}${link ? ` · <a class="acd-link" data-go="${esc(link[1])}">${esc(link[0])} →</a>` : ''}</span>
				</header>
				<div class="acd-sg-b ${cls}">${cells.join('')}</div>
			</section>`;
		}
		const amt = (label, v, sub, key, extra) => cell(Object.assign({ label, v, sub, key, kind: 'amt' }, extra || {}));
		const cnt = (label, v, unit, sub, key) => cell({ label, v, sub, key, kind: 'cnt', unit });
		const odTag = N(od.balance) < 0 ? { text: 'Overdrawn', cls: 'bad' } : null;

		$cards.html(`
			${panel('Sales & bills', range_txt, 'c4', [
				amt('Per Day Outgoing Bill', fl.outgoing_bill, 'Sales, net of tax', 'sales'),
				cnt('Per Day Sales Return', fl.sales_return_count, 'returns', 'Return invoices', 'returns'),
				cnt('Purchase Invoice Count', fl.purchase_invoice_count, 'bills', 'Incoming bills booked', 'pinv'),
				cnt('Sales Invoice Count [Plant]', (whc['Plant'] || {}).count, 'bills', 'Dispatch Cold Room', 'wh:Dispatch Cold Room - BDF'),
				cnt('Sales Invoice Count [Depo]', (whc['Depo'] || {}).count, 'bills', 'Depo Warehouse', 'wh:Depo Warehouse - BDF'),
				amt('Invoice Total Amount [Plant]', (whc['Plant'] || {}).amount, 'Incl. tax, rounded', 'wh:Dispatch Cold Room - BDF'),
				amt('Invoice Total Amount [Depo]', (whc['Depo'] || {}).amount, 'Incl. tax, rounded', 'wh:Depo Warehouse - BDF'),
				amt('Invoice Total Amount [Sanjay Market Depo]', (whc['Sanjay Market'] || {}).amount, 'Incl. tax, rounded', 'wh:BDF Warehouse - Sanjay Market - BDF'),
			], ['Sales Invoices', 'sales'])}

			${panel('Cash', range_txt, 'c4 cash', [
				amt('Cash', d.cash_total, 'All five cash modes combined', 'recv', { feat: true }),
				amt('Total All Routes Cash', cash['All Routes Cash'], 'ALL ROUTES CASH', 'mode:ALL ROUTES CASH'),
				amt('Total Warehouse Cash', cash['Warehouse Cash'], 'Warehouse Cash, received', 'mode:Warehouse Cash'),
				amt('Total Plant Cash', cash['Plant Cash'], 'Plant Cash', 'mode:Plant Cash'),
				amt('Total Petty Cash BCO', cash['Petty Cash BCO'], 'PETTY CASH BCO', 'mode:PETTY CASH BCO'),
				amt('Total Cash in Hand BCO', cash['Cash In Hand BCO'], 'Cash In Hand BCO', 'mode:Cash In Hand BCO'),
				amt('Cash in Hand BCO Balance', bal.cash_in_hand_bco, `GL balance · ${asof}`, `gl:${BCO}`),
			], ['Payment Entries', 'recv'])}

			<div class="acd-sg-row">
				${panel('Bank', `${range_txt} · balances as of ${asof}`, 'c3', [
					amt('ICICI OD Receive Amount', od.receive, 'Into OD 221255', `bankrecv:${OD}`),
					amt('ICICI OD Pay Amount', od.pay, 'From OD 221255', `bankpay:${OD}`),
					amt('ICICI OD Balance Amount', od.balance, 'GL balance', `gl:${OD}`, { tag: odTag }),
					amt('ICICI CA 0325 Receive Amount', ca.receive, 'Into CA 0325', `bankrecv:${CA}`),
					amt('ICICI CA 0325 Pay Amount', ca.pay, 'From CA 0325', `bankpay:${CA}`),
					amt('ICICI CA 0325 Balance Amount', ca.balance, 'GL balance', `gl:${CA}`),
				])}
				${panel('Stock & assets', 'current valuation', 'c3', [
					amt('Sum of Stock Value (Depo)', st.depo, 'Depo Warehouse', 'stock:Depo Warehouse - BDF'),
					amt('Audit Warehouse', st.audit, '18 audited warehouses', 'stock'),
					cnt('Total Vehicle', d.vehicles, 'vehicles', 'On record', 'vehicle'),
				], ['Stock Balance', 'stock'])}
			</div>
		`);
	}

	function modeName(label) {
		return ({ 'All Routes Cash': 'ALL ROUTES CASH', 'Petty Cash BCO': 'PETTY CASH BCO' })[label] || label;
	}

	function row(label, value, key, note) {
		return `<div class="acd-row ${key ? 'click' : ''}" ${key ? `data-go="${esc(key)}" tabindex="0"` : ''}>
			<div class="n">${esc(label)}${note ? `<small>${esc(note)}</small>` : ''}</div>
			<div class="a num ${N(value) < 0 ? 'acd-neg' : ''}" title="${full(value)}">${money(value)}</div>
		</div>`;
	}

	// A total plus its parts, each with a share bar.
	function split_card(title, rows, sub, linkText, linkKey, color, totalOverride) {
		const total = totalOverride != null ? N(totalOverride) : rows.reduce((a, r) => a + N(r[1]), 0);
		return card_shell(title, sub, `
			<div class="acd-total num" title="${full(total)}">${money(total)}</div>
			<div class="acd-rows">
				${rows.map(([lbl, val, key]) => `
					<div class="acd-row ${key ? 'click' : ''}" ${key ? `data-go="${esc(key)}" tabindex="0"` : ''}>
						<div class="n">${esc(lbl)}</div>
						<div class="a num" title="${full(val)}">${money(val)}<small>${pct(val, total).toFixed(0)}%</small></div>
						<div class="acd-bar"><i style="width:${pct(val, total)}%;${color ? `background:${color}` : ''}"></i></div>
					</div>`).join('')}
			</div>`, linkText, linkKey);
	}

	// Selected Customer Group / Supplier Group per card; kept across reloads.
	const party_group = { ar: '', ap: '' };
	const OUT = {
		ar: { title: 'Customers owe us', noun: 'customers', one: 'customer', adv: 'advances received', party_type: 'Customer', link: 'Receivable Summary', all: 'All customer groups' },
		ap: { title: 'We owe vendors', noun: 'suppliers', one: 'supplier', adv: 'advances paid', party_type: 'Supplier', link: 'Payable Summary', all: 'All supplier groups' },
	};

	function outstanding_card(key, all) {
		const cfg = OUT[key];
		const groups = all.groups || [];
		if (party_group[key] && !groups.some((g) => g.group === party_group[key])) party_group[key] = '';
		const sel = party_group[key];
		const o = sel ? Object.assign({ count: 0 }, groups.find((g) => g.group === sel)) : all;
		const count = sel ? N(o.owing_count) : N(o.count);
		const nouns = (n) => `${n} ${n === 1 ? cfg.one : cfg.noun}`;
		const share = (v) => { const x = pct(v, all.owed); return x > 0 && x < 1 ? '<1%' : `${x.toFixed(0)}%`; };

		const options = [`<option value="">${esc(cfg.all)} (${groups.length})</option>`].concat(groups.map((g) =>
			`<option value="${esc(g.group)}" ${g.group === sel ? 'selected' : ''}>${esc(g.group)} · ${money(g.owed)}</option>`)).join('');

		const ageing = o.ageing || [];
		const total = ageing.reduce((a, b) => a + N(b.value), 0);
		const shades = ['--acd-age-1', '--acd-age-2', '--acd-age-3', '--acd-age-4', '--acd-age-5'];
		const bar = ageing.map((b, i) => N(b.value) > 0
			? `<i style="flex:${N(b.value)}; background:var(${shades[i]})" title="${esc(b.label)} days: ${full(b.value)}"></i>` : '').join('');
		const legend = ageing.map((b, i) => `
			<div><div class="k"><i style="background:var(${shades[i]})"></i>${esc(b.label)} d</div>
			<div class="v num" title="${full(b.value)}">${money(b.value)}</div></div>`).join('');
		const tops = (o.top || []).map((p) => `
			<div class="acd-row click" data-go="party:${cfg.party_type}:${esc(p.party)}" tabindex="0">
				<div class="n" title="${esc(p.name)}">${esc(p.name)}<small>${esc(p.party)}</small></div>
				<div class="a num" title="${full(p.value)}">${money(p.value)}</div>
				<div class="acd-bar"><i style="width:${pct(p.value, (o.top[0] || {}).value)}%"></i></div>
			</div>`).join('');

		// Group breakdown (only when showing all groups); a click selects the group.
		const owing_groups = groups.filter((g) => N(g.owed) > 0);
		const by_group = !sel && owing_groups.length ? `
			<div class="acd-sec" style="margin:16px 0 0"><span class="sub">By ${cfg.party_type.toLowerCase()} group</span></div>
			<div class="acd-rows" style="margin-top:4px">${owing_groups.slice(0, 8).map((g) => `
				<div class="acd-row click acd-pick" data-group="${esc(g.group)}" tabindex="0" title="Show only ${esc(g.group)}">
					<div class="n">${esc(g.group)}<small>${nouns(N(g.owing_count))}</small></div>
					<div class="a num" title="${full(g.owed)}">${money(g.owed)}<small>${share(g.owed)}</small></div>
					<div class="acd-bar"><i style="width:${pct(g.owed, all.owed)}%"></i></div>
				</div>`).join('')}
				${owing_groups.length > 8 ? `<div class="acd-note" style="margin-top:6px">+ ${owing_groups.length - 8} more groups in the filter above</div>` : ''}
			</div>` : '';

		const go_key = sel ? `${key}:${sel}` : key;
		return `<div class="acd-card acd-out" data-k="${key}">
			<div class="acd-card-h">
				<div style="min-width:0"><h4>${esc(cfg.title)}${sel ? ` <span class="acd-gtag">${esc(sel)}</span>` : ''}</h4>
					<div class="sub">${nouns(count)} · ${money(o.advances)} ${cfg.adv}</div></div>
				<div class="acd-out-ctl">
					<select class="acd-gsel" aria-label="Filter by ${cfg.party_type.toLowerCase()} group">${options}</select>
					<a class="acd-link" data-go="${esc(go_key)}">${esc(cfg.link)} →</a>
				</div>
			</div>
			<div class="acd-card-b">
				<div class="acd-total num" title="${full(o.owed)}">${money(o.owed)}</div>
				${total > 0 ? `<div class="acd-age" role="img" aria-label="Ageing of ${esc(cfg.title)}">${bar}</div>
				<div class="acd-age-legend">${legend}</div>` : ''}
				${by_group}
				<div class="acd-sec" style="margin:16px 0 0"><span class="sub">Largest balances${sel ? ` in ${esc(sel)}` : ''}</span></div>
				<div class="acd-rows" style="margin-top:4px">${tops || '<div class="acd-empty">Nothing outstanding</div>'}</div>
				<div class="acd-note">Ageing assumes payments clear the oldest bills first, so what is still owed sits in the most recent bills.</div>
			</div>
		</div>`;
	}

	function rerender_out(key) {
		if (!last) return;
		const data = key === 'ar' ? (last.receivable || {}) : (last.payable || {});
		$out.find(`.acd-out[data-k="${key}"]`).replaceWith(outstanding_card(key, data));
	}
	$root.on('change', '.acd-gsel', function () {
		const key = $(this).closest('.acd-out').data('k');
		party_group[key] = this.value;
		rerender_out(key);
	});
	$root.on('click keydown', '.acd-pick', function (e) {
		if (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ') return;
		e.preventDefault();
		const key = $(this).closest('.acd-out').data('k');
		party_group[key] = this.dataset.group;
		rerender_out(key);
	});

	function render_attention(alerts) {
		if (!alerts.length) { $attn.html(`<span class="chip"><span class="ic">✓</span> Nothing needs attention</span>`); return; }
		$attn.html(alerts.map((a) => {
			const emi = /EMI/i.test(a.label);
			return `<span class="chip ${emi ? 'crit' : ''}" title="${full(a.value)}">
				<span class="ic" aria-hidden="true">${emi ? '⏰' : '●'}</span>${esc(a.label)} <b class="num">${money(a.value)}</b></span>`;
		}).join(''));
	}

	// ---- charts (frappe.Chart; rebuilt on each render) ----
	function chart(sel, cfg) {
		const $el = $root.find(sel);
		$el.empty();
		const has = (cfg.data.datasets || []).some((ds) => (ds.values || []).some((v) => N(v) !== 0));
		if (!has) { $el.html('<div class="acd-empty">No activity in this period</div>'); return; }
		return new frappe.Chart($el[0], Object.assign({
			height: 220,
			axisOptions: { xAxisMode: 'tick', yAxisMode: 'span', xIsSeries: 1, shortenYAxisNumbers: 1 },
			barOptions: { spaceRatio: 0.45 },
			lineOptions: { regionFill: 1, hideDots: 0, dotSize: 4 },
			tooltipOptions: { formatTooltipY: (v) => money(v) },
		}, cfg));
	}

	// Chart hues follow the theme (validated separately for light and dark).
	const is_dark = () => document.documentElement.getAttribute('data-theme') === 'dark';
	const C = () => (is_dark() ? { blue: '#4a9bf0', orange: '#ec7a40' } : { blue: '#257de0', orange: '#f47230' });

	function render_trends(t, m) {
		const { blue, orange } = C();
		const L = t.labels || [];
		chart('#acd-ch-sc', { type: 'bar', colors: [blue, orange],
			data: { labels: L, datasets: [{ name: 'Sales', values: t.sales || [] }, { name: 'Collections', values: t.collection || [] }] } });
		chart('#acd-ch-cf', { type: 'bar', colors: [blue],
			data: { labels: L, datasets: [{ name: 'Net cash flow', values: t.cashflow || [] }] } });
		chart('#acd-ch-12', { type: 'bar', colors: [blue, orange],
			data: { labels: m.labels || [], datasets: [{ name: 'Sales', values: m.sales || [] }, { name: 'Purchases', values: m.purchases || [] }] } });
		chart('#acd-ch-ar', { type: 'line', colors: [blue],
			data: { labels: L, datasets: [{ name: 'Receivable', values: t.outstanding || [] }] } });
	}

	function render_pl_chart(months) {
		const { blue } = C();
		chart('#acd-ch-pl', { type: 'bar', colors: [blue], height: 200,
			data: { labels: months.map((x) => moment(x.month + '-01').format('MMM')),
				datasets: [{ name: 'Net profit', values: months.map((x) => x.net) }] } });
	}

	// =====================================================================
	// START - default to Today, auto-load, then filter changes drive reloads.
	// =====================================================================
	let theme_now = document.documentElement.getAttribute('data-theme');
	new MutationObserver(() => {
		const t = document.documentElement.getAttribute('data-theme');
		if (t !== theme_now) { theme_now = t; if (last) render(last); }
	}).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

	set_seg('today');
	apply_period('today');
	setTimeout(() => { load_data(); ready = true; }, 150);
};
