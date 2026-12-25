frappe.pages['vehicle-expense-dashboard'].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __('Vehicle Expenses'),
		single_column: true,
	});

	const METHOD = 'dairy.dairy.page.vehicle_expense_dashboard.vehicle_expense_dashboard.get_vehicle_overview';
	const MAX_ROWS = 500;
	const DROP = -10; // % below the vehicle's own normal that is worth a warning
	const MIN_FILLS = 3;
	const ISSUES = {
		'Wrong KM': { color: 'red', label: __('Check KM or litres') },
		'KM Not Continuing': { color: 'red', label: __('KM does not continue') },
		'Future Date': { color: 'red', label: __('Future date') },
		'Same Slip': { color: 'orange', label: __('Slip no. repeated') },
		'KM Missing': { color: 'yellow', label: __('KM missing') },
	};
	const esc = (v) => frappe.utils.escape_html(String(v === null || v === undefined ? '' : v));
	const num = (v, d = 0) => format_number(v || 0, null, d);
	const money = (v) => `₹ ${num(Math.round(v || 0))}`;
	const sum = (rows, key) => rows.reduce((t, r) => t + (r[key] || 0), 0);
	// 24,59,709 is read as "24.6 lakh"; the full amount shows on hover
	const lakh = (v) => {
		v = v || 0;
		const text = v >= 9995000 ? __('₹ {0} crore', [num(v / 10000000, 2)]) : v >= 99950 ? __('₹ {0} lakh', [num(v / 100000, 1)]) : money(v);
		return `<span title="${money(v)}">${text}</span>`;
	};
	const svg = (paths) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
	const ICON = {
		fuel: svg('<path d="M3 22h12M4 9h10M14 22V4a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v18M14 13h2a2 2 0 0 1 2 2v2a2 2 0 0 0 4 0V9.8a2 2 0 0 0-.6-1.4L18 5"/>'),
		service: svg('<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9z"/>'),
	};
	const day = (v) => (v ? frappe.datetime.str_to_user(v) : '—');
	const month_name = (m) => moment(`${m}-01`).format('MMM YY');

	if (!$('#ved-styles').length) {
		$(`<style id="ved-styles">
		.ved { padding:15px 0 30px; --ved-fuel:#257de0; --ved-service:#f47230; }
		[data-theme="dark"] .ved { --ved-fuel:#338ced; --ved-service:#e76624; }
		.ved-box { background:var(--card-bg); border:1px solid var(--border-color); border-radius:var(--border-radius-md); box-shadow:var(--card-shadow); }
		.ved-sub { font-size:var(--text-xs); color:var(--text-muted); overflow-wrap:anywhere; }
		.ved-dot { width:9px; height:9px; border-radius:50%; flex:none; display:inline-block; }
		.ved-types { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:16px; }
		.ved-type { padding:7px 16px; border-radius:999px; border:1px solid var(--border-color); background:var(--card-bg); color:var(--text-color); font-size:var(--text-base); }
		.ved-type:hover { border-color:var(--gray-500); }
		.ved-type span { color:var(--text-muted); margin-left:4px; }
		.ved-type.active { background:var(--text-color); border-color:var(--text-color); color:var(--card-bg); }
		.ved-type.active span { color:inherit; opacity:.7; }
		.ved-top { display:grid; grid-template-columns:minmax(0,3fr) minmax(0,2fr); gap:16px; margin-bottom:16px; }
		.ved-hero, .ved-attn { padding:22px 24px; border-radius:14px; }
		.ved-label { font-size:var(--text-base); color:var(--text-muted); }
		.ved-big { font-size:44px; line-height:1.15; font-weight:700; letter-spacing:-0.02em; color:var(--text-color); margin:4px 0; }
		.ved-split { display:flex; gap:2px; height:14px; margin:18px 0 14px; }
		.ved-split div { min-width:4px; border-radius:4px; }
		.ved-pair { display:flex; flex-wrap:wrap; gap:14px 40px; }
		.ved-pair .m { font-size:var(--text-xl); font-weight:600; color:var(--text-color); }
		.ved-attn h4 { margin:0 0 8px; font-size:var(--text-base); font-weight:600; color:var(--text-color); }
		.ved-attn-row { display:flex; align-items:center; gap:12px; width:100%; padding:10px 0; border:0; border-top:1px solid var(--border-color); background:none; text-align:left; color:var(--text-color); font-size:var(--text-base); }
		.ved-attn-row:first-of-type { border-top:0; }
		.ved-attn-row:hover { background:var(--highlight-color); }
		.ved-attn-row .x { flex:1; }
		.ved-attn-row .go { color:var(--text-muted); }
		.ved-cards { display:grid; grid-template-columns:repeat(auto-fill,minmax(270px,1fr)); gap:16px; }
		.ved-card { padding:16px 18px; border-radius:14px; cursor:pointer; text-align:left; transition:transform .12s, box-shadow .12s; }
		.ved-card:hover { transform:translateY(-2px); box-shadow:var(--shadow-md); }
		.ved-card-top { display:flex; justify-content:space-between; align-items:center; gap:8px; }
		.ved-plate { display:inline-block; padding:3px 10px; border-radius:5px; border:1.5px solid #191919; background:#ffd43b; color:#191919; font-weight:700; letter-spacing:.04em; font-size:var(--text-base); }
		.ved-plate.gen { background:var(--subtle-fg); color:var(--text-color); border-color:var(--gray-500); letter-spacing:0; }
		.ved-card .cost { font-size:26px; font-weight:700; color:var(--text-color); margin-top:14px; }
		.ved-card .ved-split { height:8px; margin:8px 0; }
		.ved-card .mix { display:flex; justify-content:space-between; font-size:var(--text-sm); color:var(--text-muted); }
		.ved-card .avg { display:flex; justify-content:space-between; align-items:baseline; margin-top:14px; padding-top:12px; border-top:1px solid var(--border-color); font-size:var(--text-sm); color:var(--text-muted); }
		.ved-card .avg b { font-size:var(--text-xl); color:var(--text-color); }
		.ved-lead { display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:16px; margin-bottom:14px; }
		.ved-lead .ved-label { margin-bottom:8px; }
		.ved-lead .cost, .ved-need .cost { font-size:26px; font-weight:700; color:var(--text-color); margin-top:8px; }
		.ved-need { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.5fr) minmax(0,1fr); gap:28px; margin-bottom:14px; }
		.ved-need .ved-split { height:8px; margin:8px 0; background:var(--subtle-fg); border-radius:4px; }
		.ved-why { margin-top:8px; color:var(--text-color); font-size:var(--text-base); }
		.ved-why div { color:var(--text-muted); font-size:var(--text-sm); overflow-wrap:anywhere; }
		.ved-need .mixrow { display:flex; justify-content:space-between; gap:10px; margin-top:8px; color:var(--text-color); font-size:var(--text-sm); }
		.ved-need .mixrow > span:last-child { white-space:nowrap; font-variant-numeric:tabular-nums; }
		.ved-one { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:16px; align-items:start; }
		.ved-panel { padding:18px 20px; border-radius:14px; }
		.ved-panel h4 { margin:0 0 4px; font-size:var(--text-base); font-weight:600; color:var(--text-color); }
		.ved-trend { width:100%; height:auto; display:block; margin-top:10px; }
		.ved-trend text { fill:var(--text-muted); font-size:11px; }
		.ved-step { display:flex; gap:12px; padding:10px 0; cursor:pointer; border-top:1px solid var(--border-color); }
		.ved-step:hover { background:var(--highlight-color); }
		.ved-ico { width:34px; height:34px; border-radius:50%; flex:none; display:flex; align-items:center; justify-content:center; color:#fff; }
		.ved-ico svg { width:17px; height:17px; }
		.ved-step .w { flex:1; min-width:0; color:var(--text-color); }
		.ved-step .a { font-weight:600; color:var(--text-color); white-space:nowrap; }
		@media (max-width:900px) { .ved-top, .ved-one, .ved-need { grid-template-columns:minmax(0,1fr); } .ved-big { font-size:34px; } }
		.ved-charts { display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:16px; margin-bottom:24px; }
		.ved-chart { padding:18px 20px; border-radius:14px; }
		.ved-cols { display:flex; align-items:flex-end; height:150px; margin-top:12px; border-bottom:1px solid var(--border-color); }
		.ved-col { flex:1; min-width:0; height:100%; display:flex; flex-direction:column; justify-content:flex-end; align-items:center; }
		.ved-col:hover { background:var(--highlight-color); }
		.ved-col .v { font-size:var(--text-xs); color:var(--text-color); white-space:nowrap; margin-bottom:4px; }
		.ved-col .b { width:24px; max-width:70%; border-radius:4px 4px 0 0; }
		.ved-months { display:flex; }
		.ved-months div { flex:1; min-width:0; text-align:center; font-size:var(--text-xs); color:var(--text-muted); padding-top:6px; }
		.ved-bar { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; margin-bottom:12px; color:var(--text-muted); font-size:var(--text-sm); }
		.ved-bar .btn-group { flex-wrap:wrap; }
		.ved-scroll { overflow:auto; }
		.ved-table { width:100%; font-size:var(--text-sm); color:var(--text-color); }
		.ved-table th { padding:10px 12px; font-weight:500; color:var(--text-muted); background:var(--subtle-fg); border-bottom:1px solid var(--border-color); white-space:nowrap; }
		.ved-table td { padding:9px 12px; border-bottom:1px solid var(--border-color); vertical-align:top; }
		.ved-table tr:last-child td { border-bottom:0; }
		.ved-table tr[data-log], .ved-table tr[data-vehicle] { cursor:pointer; }
		.ved-table tbody tr:hover { background:var(--highlight-color); }
		.ved-table .num { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
		.ved-table .nw { white-space:nowrap; }
		.ved-table tr.total td { font-weight:600; background:var(--subtle-fg); }
		.ved .indicator-pill { white-space:nowrap; margin:2px 4px 0 0; }
		.ved-empty { padding:60px 20px; text-align:center; color:var(--text-muted); }
		</style>`).appendTo('head');
	}

	const PERIODS = {
		'This Month': () => [moment().startOf('month'), moment()],
		'Last Month': () => [moment().subtract(1, 'month').startOf('month'), moment().subtract(1, 'month').endOf('month')],
		'Last 3 Months': () => [moment().subtract(2, 'month').startOf('month'), moment()],
		'This Financial Year': () => [moment().subtract(3, 'month').startOf('year').add(3, 'month'), moment()],
	};
	const range = (key) => PERIODS[key]().map((d) => d.format('YYYY-MM-DD'));

	let setting = true; // no reload while filters are being filled by code
	const f = {
		period: page.add_field({
			fieldname: 'period', label: __('Period'), fieldtype: 'Select',
			options: [...Object.keys(PERIODS), 'Custom Dates'].map((p) => ({ value: p, label: __(p) })),
			default: 'Last 3 Months',
			change: () => {
				if (setting || !PERIODS[f.period.get_value()]) return;
				set_dates(range(f.period.get_value())).then(load);
			},
		}),
		from: page.add_field({ fieldname: 'from_date', label: __('From Date'), fieldtype: 'Date', change: () => dates_changed() }),
		to: page.add_field({ fieldname: 'to_date', label: __('To Date'), fieldtype: 'Date', change: () => dates_changed() }),
		vehicle: page.add_field({ fieldname: 'vehicle', label: __('Vehicle'), fieldtype: 'Link', options: 'Vehicle', change: () => render() }),
	};
	page.set_primary_action(__('Refresh'), () => load(), 'refresh');

	let DATA = null;
	let VIEW = 'vehicle';
	let LOADED = '';
	const ALL = '*';
	let TYPE = ALL; // '' means vehicles with no type on the Vehicle master
	let REQUEST = 0;

	const $body = $(`
		<div class="ved">
			<div class="ved-types"></div>
			<div class="ved-back"></div>
			<div class="ved-top"></div>
			<div class="ved-charts"></div>
			<div class="ved-bar"><div class="btn-group btn-group-sm ved-tabs"></div><div class="ved-count"></div></div>
			<div class="ved-content"></div>
		</div>`).appendTo(page.body);

	function set_dates([from, to]) {
		setting = true;
		return Promise.all([f.from.set_value(from), f.to.set_value(to)]).then(() => { setting = false; });
	}

	function dates_changed() {
		if (setting || !f.from.get_value() || !f.to.get_value()) return;
		if (`${f.from.get_value()}|${f.to.get_value()}` === LOADED) return;
		setting = true;
		Promise.resolve(f.period.set_value('Custom Dates')).then(() => { setting = false; load(); });
	}

	function load() {
		const args = { from_date: f.from.get_value(), to_date: f.to.get_value() };
		if (!args.from_date || !args.to_date) return;
		const request = ++REQUEST;
		LOADED = `${args.from_date}|${args.to_date}`;
		$body.find('.ved-content').html(empty(__('Loading…')));
		frappe.call({
			method: METHOD,
			args,
			callback: (r) => {
				if (request !== REQUEST) return; // a newer period was picked meanwhile
				DATA = r.message;
				render();
			},
			error: () => {
				if (request !== REQUEST) return;
				DATA = null;
				$body.find('.ved-types, .ved-back, .ved-top, .ved-charts, .ved-tabs, .ved-count').empty();
				$body.find('.ved-content').html(empty(__('Could not load. Click Refresh to try again.')));
			},
		});
	}

	function current() {
		const v = f.vehicle.get_value();
		const mine = (list) => list.filter((r) => (v ? r.vehicle === v : in_type(r.vehicle)));
		const rows = mine(DATA.rows);
		return {
			rows,
			fuel: rows.filter((r) => r.type === 'Fuel Refill'),
			service: rows.filter((r) => r.type === 'Service'),
			check: rows.filter((r) => r.issues.length),
			vehicles: mine(DATA.vehicles),
			drafts: mine(DATA.drafts),
			expiries: mine(DATA.expiries),
			needs: mine(DATA.service).filter((r) => r.amount),
			months: v || TYPE !== ALL ? months_of(rows) : DATA.months,
		};
	}

	function type_of(vehicle) {
		return DATA.types[vehicle] || '';
	}

	function in_type(vehicle) {
		return TYPE === ALL || type_of(vehicle) === TYPE;
	}

	// One button per type that has vehicles in this period; vehicles without a type come last
	function render_types() {
		const counts = {};
		DATA.vehicles.forEach((x) => { counts[type_of(x.vehicle)] = (counts[type_of(x.vehicle)] || 0) + 1; });
		if (TYPE !== ALL && !counts[TYPE]) counts[TYPE] = 0; // keep the chosen type visible in an empty period
		const types = Object.keys(counts).sort((a, b) => (!a) - (!b) || counts[b] - counts[a] || a.localeCompare(b));
		const buttons = [[ALL, __('All'), DATA.vehicles.length], ...types.map((t) => [t, t ? __(t) : __('Type not set'), counts[t]])];
		$body.find('.ved-types').html(types.length > 1 || TYPE !== ALL ? buttons.map(([key, label, n]) => `
			<button class="ved-type${key === TYPE ? ' active' : ''}" data-type="${esc(key)}" aria-pressed="${key === TYPE}">${esc(label)} <span>${n}</span></button>`).join('') : '');
	}

	function months_of(rows) {
		return DATA.months.map(({ month }) => {
			const list = rows.filter((r) => r.day.startsWith(month));
			const fuel = list.filter((r) => r.type === 'Fuel Refill');
			const service = list.filter((r) => r.type === 'Service');
			return {
				month, fuel: sum(fuel, 'amount'), litres: sum(fuel, 'fuel_qty'), fills: fuel.length,
				service: sum(service, 'amount'), services: service.length,
			};
		});
	}

	const VIEWS = {
		vehicle: { label: __('Vehicles'), rows: (d) => d.vehicles, html: cards_html },
		needs: { label: __('Who Needs More Service'), rows: (d) => d.needs, html: needs_html },
		fuel: { label: __('Fuel'), rows: (d) => d.fuel, html: fuel_html },
		service: { label: __('Service'), rows: (d) => d.service, html: service_html },
		month: { label: __('By Month'), rows: (d) => d.months, html: month_html },
		table: { label: __('Compare'), rows: (d) => d.vehicles, html: vehicle_html },
		check: { label: __('To Check'), rows: (d) => d.check, html: fuel_html },
		drafts: { label: __('Drafts'), rows: (d) => d.drafts, html: draft_html },
		expiry: { label: __('Papers Expiring'), rows: (d) => d.expiries, html: expiry_html },
	};

	function render() {
		if (!DATA) return;
		const d = current();
		render_types();
		render_top(d);
		$body.find('.ved-charts').html(
			chart(d.months, 'fuel', __('Fuel, month by month')) + chart(d.months, 'service', __('Service, month by month')));
		$body.find('.ved-tabs').html(Object.entries(VIEWS).map(([key, v]) => `
			<button class="btn btn-default${key === VIEW ? ' active' : ''}" data-view="${key}">${key === 'vehicle' && f.vehicle.get_value() ? __('Overview') : `${v.label} (${v.rows(d).length})`}</button>`).join(''));
		const rows = VIEWS[VIEW].rows(d);
		$body.find('.ved-count').text(rows.length > MAX_ROWS
			? __('Showing the latest {0} of {1}. Pick a vehicle or a shorter period to see the rest.', [MAX_ROWS, rows.length]) : '');
		$body.find('.ved-content').html(rows.length ? VIEWS[VIEW].html(rows.slice(0, MAX_ROWS)) : empty(__('Nothing to show here')));
	}

	function split_bar(fuel, service) {
		if (!(fuel + service)) return '';
		return `<div class="ved-split">${[['fuel', fuel], ['service', service]].filter(([, v]) => v > 0)
			.map(([k, v]) => `<div style="flex:${v};background:var(--ved-${k})"></div>`).join('')}</div>`;
	}

	function render_top(d) {
		const v = f.vehicle.get_value();
		const fuel = sum(d.fuel, 'amount');
		const service = sum(d.service, 'amount');
		const km = sum(d.vehicles, 'km');
		// km / km-per-litre = the litres those km were run on
		const litres = d.vehicles.reduce((t, x) => t + (x.kmpl ? x.km / x.kmpl : 0), 0);
		const part = (key, label, amount, note) => `
			<div><div class="ved-label"><span class="ved-dot" style="background:var(--ved-${key})"></span> ${label}</div>
			<div class="m">${lakh(amount)}</div><div class="ved-sub">${note}</div></div>`;

		$body.find('.ved-back').html(v
			? `<div style="display:flex;align-items:center;gap:12px;margin-bottom:14px"><button class="btn btn-default btn-sm" data-all>&larr; ${__('All vehicles')}</button>${plate(d.vehicles[0] || { vehicle: v })}</div>` : '');
		$body.find('.ved-top').html(`
			<div class="ved-box ved-hero">
				<div class="ved-label">${v ? __('Spent on this vehicle') : TYPE === ALL ? __('Spent on vehicles') : TYPE ? __('Spent on {0}', [esc(__(TYPE))]) : __('Spent on vehicles with no type')}</div>
				<div class="ved-big">${lakh(fuel + service)}</div>
				<div class="ved-label">${compare(fuel + service, v)}</div>
				${split_bar(fuel, service)}
				<div class="ved-pair">
					${part('fuel', __('Fuel'), fuel, __('{0} litres', [num(sum(d.fuel, 'fuel_qty'))]))}
					${part('service', __('Service'), service, __('{0} entries', [d.service.length]))}
					<div><div class="ved-label">${__('Average')}</div><div class="m">${litres ? __('{0} km per litre', [num(km / litres, 1)]) : '—'}</div>
					<div class="ved-sub">${__('over {0} km', [num(km)])}</div></div>
				</div>
			</div>
			<div class="ved-box ved-attn"><h4>${__('Needs attention')}</h4>${attention(d, v)}</div>`);
	}

	function compare(total, v) {
		if (!DATA.previous) return '';
		const before = v ? DATA.previous[v] || 0 : Object.entries(DATA.previous).reduce((t, [name, x]) => t + (in_type(name) ? x : 0), 0);
		if (!before) return '';
		const change = Math.round(((total - before) / before) * 100);
		const than = __('than the {0} days before', [DATA.days]);
		if (!change) return __('Same as the {0} days before', [DATA.days]);
		return `<b style="color:var(--text-color)">${change > 0 ? '▲' : '▼'} ${Math.abs(change)}% ${change > 0 ? __('more') : __('less')}</b> ${than}`;
	}

	function attention(d, v) {
		const rows = [];
		const low = d.vehicles.filter(is_low).sort((a, b) => a.change - b.change);
		low.slice(0, 3).forEach((x) => rows.push(['red', __('{0} is giving {1}% less average than usual', [v ? __('This vehicle') : `<b>${esc(x.vehicle)}</b>`, num(-x.change)]), v ? '' : `data-vehicle="${esc(x.vehicle)}"`]));
		if (low.length > 3) rows.push(['red', __('{0} more vehicles have a lower average', [low.length - 3]), 'data-view="table"']);
		const costly = d.needs.filter(is_costly).sort((a, b) => b.times - a.times)[0];
		if (costly) rows.push(['red', __('{0} costs {1} times more in service per KM than {2}', [v ? __('This vehicle') : `<b>${esc(costly.vehicle)}</b>`, num(costly.times, 1), others(costly)]), 'data-view="needs"']);
		const oil = d.needs.filter((x) => x.oil_due);
		if (oil.length) rows.push(['orange', v ? __('No engine oil change entered for {0} km', [num(oil[0].oil_km)]) : __('{0} vehicles may be due for engine oil', [`<b>${oil.length}</b>`]), 'data-view="needs"']);
		const count = (list) => new Set(list.map((x) => x.vehicle)).size;
		const expired = count(d.expiries.filter((x) => x.days < 0));
		const soon = count(d.expiries.filter((x) => x.days >= 0));
		if (expired) rows.push(['red', v ? __('Papers have expired') : __('{0} vehicles have expired papers', [`<b>${expired}</b>`]), 'data-view="expiry"']);
		if (soon) rows.push(['orange', v ? __('Papers expire within 30 days') : __('{0} vehicles have papers expiring within 30 days', [`<b>${soon}</b>`]), 'data-view="expiry"']);
		if (d.check.length) rows.push(['orange', __('{0} fuel entries look wrong', [`<b>${d.check.length}</b>`]), 'data-view="check"']);
		if (d.drafts.length) rows.push(['gray', __('{0} entries are not submitted yet', [`<b>${d.drafts.length}</b>`]), 'data-view="drafts"']);
		if (!rows.length) return `<div class="ved-attn-row"><span class="ved-dot" style="background:var(--green-500)"></span>${__('All good. Nothing to look at.')}</div>`;
		return rows.map(([color, text, go]) => `
			<button class="ved-attn-row" ${go} data-jump><span class="ved-dot" style="background:var(--${color}-500)"></span><span class="x">${text}</span>${go ? '<span class="go">&rsaquo;</span>' : ''}</button>`).join('');
	}

	const others = (r) => (r.compared_with ? __('other {0} vehicles', [esc(__(r.compared_with))]) : __('the other vehicles'));

	// Costly = 30% or more above similar vehicles per KM, and not just a small bill
	function is_costly(r) {
		const bills = DATA.service.filter((x) => x.km && x.amount).map((x) => x.amount).sort((a, b) => a - b);
		return r.times >= 1.3 && r.amount >= (bills[Math.floor(bills.length / 2)] || 0);
	}

	function verdict(r) {
		if (!r.km) return ['gray', r.generator ? __('Generator') : __('KM not known')];
		if (is_costly(r)) return ['red', __('High for its KM')];
		if (r.times >= 1.3) return ['orange', __('Small bill, but high for its KM')];
		return ['green', __('Normal for its KM')];
	}

	function needs_html(rows) {
		const max = Math.max(...rows.map((r) => r.amount));
		const top = rows[0];
		const costly = rows.filter(is_costly).sort((a, b) => b.times - a.times)[0];
		const lead = f.vehicle.get_value() ? '' : `
			<div class="ved-lead">
				<div class="ved-box ved-panel"><div class="ved-label">${__('Highest service bill')}</div>${plate(top)}
					<div class="cost">${lakh(top.amount)}</div><div class="ved-sub">${top.km ? __('in {0} KM', [num(top.km)]) : ''}</div></div>
				${costly ? `<div class="ved-box ved-panel"><div class="ved-label">${__('Costs the most for its running')}</div>${plate(costly)}
					<div class="cost">${__('{0} times', [num(costly.times, 1)])}</div><div class="ved-sub">${__('₹ {0} for every 1,000 KM, {1} ₹ {2}', [num(costly.per_1000), others(costly), num(costly.usual_per_1000)])}</div></div>` : ''}
			</div>`;
		return `${lead}
			<div class="ved-sub" style="margin-bottom:12px">${__('Service in the 12 months up to {0}. Reasons are pointers from the entries; a mechanic should confirm them.', [day(f.to.get_value())])}</div>
			${rows.map((r) => {
				const [color, text] = verdict(r);
				return `
				<div class="ved-box ved-panel ved-need">
					<div>
						<div class="ved-card-top" style="justify-content:flex-start;flex-wrap:wrap"><span data-vehicle="${esc(r.vehicle)}" style="cursor:pointer">${plate(r)}</span><span class="indicator-pill ${color}">${text}</span></div>
						<div class="cost">${lakh(r.amount)}</div>
						<div class="ved-split"><div style="width:${(r.amount / max) * 100}%;background:var(--ved-service)"></div></div>
						<div class="ved-sub">${[__('{0} visits', [r.visits]), r.km && __('about {0} KM', [num(r.km)]), r.per_1000 && __('₹ {0} per 1,000 KM', [num(r.per_1000)]), r.usual_per_1000 && r.per_1000 && __('usual ₹ {0}', [num(r.usual_per_1000)])].filter(Boolean).join(' &middot; ')}</div>
					</div>
					<div>
						<div class="ved-label">${__('Possible reasons')}</div>
						${r.reasons.map(([head, detail]) => `<div class="ved-why"><b>${esc(__(head))}</b><div>${esc(detail)}</div></div>`).join('') || `<div class="ved-why">${__('Nothing unusual. Regular service only.')}</div>`}
						${r.oil_due ? `<div class="ved-why"><b>${__('Engine oil may be due')}</b><div>${__('last entered {0}, about {1} KM ago; usually done every {2} KM', [day(r.oil_date), num(r.oil_km), num(r.oil_usual)])}</div></div>` : ''}
					</div>
					<div>
						<div class="ved-label">${__('Money went to')}</div>
						${r.work.slice(0, 4).map((w) => `<div class="mixrow"><span>${esc(__(w.kind))} <span class="ved-sub">${w.times > 1 ? __('{0} times', [w.times]) : ''}</span></span><span>${money(w.amount)}</span></div>`).join('')}
					</div>
				</div>`;
			}).join('')}`;
	}

	function plate(v) {
		return `<span class="ved-plate${v.generator ? ' gen' : ''}">${esc(v.vehicle)}</span>`;
	}

	function status(v) {
		if (v.generator) return ['gray', __('Generator')];
		if (is_low(v)) return ['red', __('Average down {0}%', [num(-v.change)])];
		if (!v.kmpl || !v.normal || v.good_fills < MIN_FILLS) return ['gray', __('Too few KM entries')];
		return ['green', __('Average normal')];
	}

	function cards_html(rows) {
		if (f.vehicle.get_value()) return one_html(rows[0]);
		return `<div class="ved-cards">${rows.map((v) => {
			const [color, text] = status(v);
			const papers_due = DATA.expiries.some((x) => x.vehicle === v.vehicle && x.days < 0);
			return `
				<div class="ved-box ved-card" data-vehicle="${esc(v.vehicle)}" tabindex="0" role="button">
					<div class="ved-card-top">${plate(v)}<span class="ved-sub">${esc(__(type_of(v.vehicle)))}</span></div>
					<div class="cost">${lakh(v.fuel + v.service)}</div>
					${split_bar(v.fuel, v.service)}
					<div class="mix"><span>${__('Fuel')} ${lakh(v.fuel)}</span><span>${__('Service')} ${v.service ? lakh(v.service) : '—'}</span></div>
					<div class="avg"><span><b>${v.kmpl ? num(v.kmpl, 1) : '—'}</b> ${__('km per litre')}</span><span>${v.normal ? __('usual {0}', [num(v.normal, 1)]) : ''}</span></div>
					<div style="margin-top:8px"><span class="indicator-pill ${color}">${text}</span>${papers_due ? `<span class="indicator-pill red">${__('Papers expired')}</span>` : ''}</div>
				</div>`;
		}).join('')}</div>`;
	}

	function one_html(v) {
		const rows = current().rows;
		const steps = rows.slice(0, 30).map((r) => {
			const is_fuel = r.type === 'Fuel Refill';
			const work = r.service_items.map((i) => i.item);
			const text = is_fuel
				? __('{0} litres of fuel', [num(r.fuel_qty, 1)])
				: esc(work.slice(0, 3).join(', ')) + (work.length > 3 ? ` ${__('and {0} more', [work.length - 3])}` : '');
			const note = [day(r.day), esc(r.supplier_name || r.supplier), is_fuel && r.kmpl && !r.issues.length ? __('{0} km per litre', [num(r.kmpl, 1)]) : ''].filter(Boolean).join(' &middot; ');
			return `
				<div class="ved-step" data-log="${esc(r.name)}">
					<div class="ved-ico" style="background:var(--ved-${is_fuel ? 'fuel' : 'service'})">${is_fuel ? ICON.fuel : ICON.service}</div>
					<div class="w">${text || __('Service')}<div class="ved-sub">${note}</div>${r.issues.map((i) => `<span class="indicator-pill ${ISSUES[i].color}">${ISSUES[i].label}</span>`).join('')}</div>
					<div class="a">${money(r.amount)}</div>
				</div>`;
		}).join('');
		return `
			<div class="ved-one">
				<div class="ved-box ved-panel"><h4>${__('Average at each fuel fill')}</h4>${trend(v, rows)}</div>
				<div class="ved-box ved-panel"><h4>${__('What happened, latest first')}</h4>${steps}
					${rows.length > 30 ? `<div class="ved-sub" style="padding-top:10px">${__('Showing the latest 30 of {0}. The Fuel and Service tabs have all of them.', [rows.length])}</div>` : ''}</div>
			</div>`;
	}

	function trend(v, rows) {
		const wrong = ['Wrong KM', 'KM Missing', 'KM Not Continuing'];
		const points = rows.filter((r) => r.kmpl && !r.issues.some((i) => wrong.includes(i))).reverse();
		if (points.length < 2) return `<div class="ved-empty">${v.generator ? __('A generator has no KM') : __('Too few KM entries to draw')}</div>`;
		const [W, H, L, R, T, B] = [560, 240, 34, 12, 16, 26];
		const values = [...points.map((r) => r.kmpl), ...(v.normal ? [v.normal] : [])];
		const low = Math.max(0, Math.floor(Math.min(...values) - 1));
		const high = Math.ceil(Math.max(...values) + 1);
		const x = (i) => L + (i / (points.length - 1)) * (W - L - R);
		const y = (n) => T + ((high - n) / (high - low)) * (H - T - B);
		const grid = [low, Math.round((low + high) / 2), high].map((n) => `
			<line x1="${L}" x2="${W - R}" y1="${y(n)}" y2="${y(n)}" stroke="var(--border-color)"/><text x="${L - 6}" y="${y(n) + 4}" text-anchor="end">${n}</text>`).join('');
		const usual = v.normal ? `<line x1="${L}" x2="${W - R}" y1="${y(v.normal)}" y2="${y(v.normal)}" stroke="var(--text-muted)" stroke-width="1.5" stroke-dasharray="6 4"/>` : '';
		return `
			<div class="ved-sub">${v.normal ? __('km per litre. The dashed line is its usual {0}.', [num(v.normal, 1)]) : __('km per litre')}</div>
			<svg class="ved-trend" viewBox="0 0 ${W} ${H}" role="img" aria-label="${__('Average at each fuel fill')}">
				${grid}${usual}
				<polyline fill="none" stroke="var(--ved-fuel)" stroke-width="2" stroke-linejoin="round" points="${points.map((r, i) => `${x(i)},${y(r.kmpl)}`).join(' ')}"/>
				${points.map((r, i) => `<g data-log="${esc(r.name)}" style="cursor:pointer"><circle cx="${x(i)}" cy="${y(r.kmpl)}" r="8" fill="transparent"/><circle cx="${x(i)}" cy="${y(r.kmpl)}" r="${points.length > 60 ? 2 : 4}" fill="var(--ved-fuel)"/><title>${day(r.day)}: ${num(r.kmpl, 1)} km/l</title></g>`).join('')}
				<text x="${L}" y="${H - 6}">${day(points[0].day)}</text><text x="${W - R}" y="${H - 6}" text-anchor="end">${day(points[points.length - 1].day)}</text>
			</svg>`;
	}

	// Fuel is many times bigger than service, so each has its own chart and scale
	function chart(months, key, title) {
		const max = Math.max(...months.map((m) => m[key]), 0);
		const short = (v) => (v >= 100000 ? `${num(v / 100000, 1)} L` : v >= 1000 ? `${num(v / 1000, 0)} K` : num(v));
		if (!max) return `<div class="ved-box ved-chart"><div class="t">${title}</div><div class="ved-empty">${__('No expense')}</div></div>`;
		return `
			<div class="ved-box ved-chart">
				<div class="t">${title} (₹)</div>
				<div class="ved-cols">${months.map((m) => `
					<div class="ved-col" title="${month_name(m.month)}: ${money(m[key])}">
						<div class="v">${m[key] ? short(m[key]) : ''}</div>
						<div class="b" style="height:${(m[key] / max) * 120}px;background:var(--ved-${key})"></div>
					</div>`).join('')}</div>
				<div class="ved-months">${months.map((m) => `<div>${month_name(m.month)}</div>`).join('')}</div>
			</div>`;
	}

	function is_low(v) {
		return v.change !== null && v.change <= DROP && v.good_fills >= MIN_FILLS;
	}

	function vehicle_html(rows) {
		const body = rows.map((v) => `
			<tr data-vehicle="${esc(v.vehicle)}" title="${__('Click to see only this vehicle')}">
				<td class="nw">${esc(v.vehicle)}</td>
				<td class="num">${money(v.fuel)}<div class="ved-sub">${__('{0} fills', [v.fills])}</div></td>
				<td class="num">${num(v.litres, 1)}</td>
				<td class="num">${v.km ? num(v.km) : '—'}</td>
				<td class="num">${v.kmpl ? num(v.kmpl, 2) : v.generator ? __('Generator') : '—'}</td>
				<td class="num">${v.normal ? num(v.normal, 2) : '—'}${is_low(v) ? `<div><span class="indicator-pill red">${__('{0}% lower', [num(-v.change, 0)])}</span></div>` : ''}</td>
				<td class="num">${v.fuel_per_km ? `₹ ${num(v.fuel_per_km, 2)}` : '—'}</td>
				<td class="num">${v.services ? money(v.service) : '—'}${v.services ? `<div class="ved-sub">${__('{0} entries', [v.services])}</div>` : ''}</td>
				<td class="num">${money(v.fuel + v.service)}</td>
			</tr>`);
		body.push(`
			<tr class="total"><td>${__('Total')}</td><td class="num">${money(sum(rows, 'fuel'))}</td><td class="num">${num(sum(rows, 'litres'), 1)}</td>
			<td class="num">${num(sum(rows, 'km'))}</td><td></td><td></td><td></td>
			<td class="num">${money(sum(rows, 'service'))}</td><td class="num">${money(sum(rows, 'fuel') + sum(rows, 'service'))}</td></tr>`);
		return table([__('Vehicle'), [__('Fuel Expense')], [__('Litres')], [__('KM Run')], [__('Average km/l')], [__('Normal km/l')],
			[__('Fuel Cost per KM')], [__('Service Expense')], [__('Fuel + Service')]], body)
			+ `<div class="ved-sub" style="margin-top:8px">${__('Normal is the vehicle\'s usual km/l over the 12 months before this period. Fills with a missing or wrong KM are left out of KM Run, Average and Fuel Cost per KM.')}</div>`;
	}

	function fuel_html(rows) {
		return table([__('Date'), __('Vehicle'), __('Pump'), [__('Litres')], [__('Rate')], [__('Amount')], [__('KM Reading')], [__('KM Run')], [__('km/l')], __('Papers'), __('To Check')],
			rows.map((r) => `
				<tr data-log="${esc(r.name)}">
					<td class="nw">${day(r.day)}<div class="ved-sub">${esc(r.name)}</div></td>
					<td class="nw">${esc(r.vehicle)}</td>
					<td>${esc(r.supplier_name || r.supplier)}${r.invoice_reference ? `<div class="ved-sub">${__('Slip {0}', [esc(r.invoice_reference)])}</div>` : ''}</td>
					<td class="num">${num(r.fuel_qty, 2)}</td>
					<td class="num">${num(r.fuel_price, 2)}</td>
					<td class="num">${money(r.amount)}</td>
					<td class="num">${r.current_odometer_reading ? num(r.current_odometer_reading) : '—'}${r.last_odometer_reading ? `<div class="ved-sub">${__('from {0}', [num(r.last_odometer_reading)])}</div>` : ''}</td>
					<td class="num">${r.km ? num(r.km) : '—'}</td>
					<td class="num">${r.kmpl ? num(r.kmpl, 1) : '—'}</td>
					<td>${papers(r)}</td>
					<td>${r.issues.map((i) => `<span class="indicator-pill ${ISSUES[i].color}">${ISSUES[i].label}</span>`).join('')}</td>
				</tr>`));
	}

	function service_html(rows) {
		return table([__('Date'), __('Vehicle'), __('Supplier'), __('Work Done'), [__('At KM')], [__('Amount')], __('Papers')],
			rows.map((r) => `
				<tr data-log="${esc(r.name)}">
					<td class="nw">${day(r.day)}<div class="ved-sub">${esc(r.name)}</div></td>
					<td class="nw">${esc(r.vehicle)}</td>
					<td>${esc(r.supplier_name || r.supplier) || '—'}</td>
					<td>${r.service_items.map((i) => `<div>${esc(i.item)} <span class="ved-sub">${money(i.amount)}</span></div>`).join('') || '—'}</td>
					<td class="num">${r.service_kilometer ? num(r.service_kilometer) : '—'}</td>
					<td class="num">${money(r.amount)}</td>
					<td>${papers(r)}</td>
				</tr>`));
	}

	function draft_html(rows) {
		return table([__('Date'), __('Type'), __('Vehicle'), __('Supplier'), [__('Amount')], __('Papers')],
			rows.map((r) => `
				<tr data-log="${esc(r.name)}">
					<td class="nw">${day(r.day)}<div class="ved-sub">${esc(r.name)}</div></td>
					<td>${esc(__(r.type))}</td>
					<td class="nw">${esc(r.vehicle)}</td>
					<td>${esc(r.supplier_name || r.supplier) || '—'}</td>
					<td class="num">${money(r.amount)}</td>
					<td>${papers(r)}</td>
				</tr>`));
	}

	function month_html(rows) {
		return table([__('Month'), [__('Fuel Expense')], [__('Litres')], [__('Fills')], [__('Service Expense')], [__('Service Entries')], [__('Fuel + Service')]],
			rows.map((m) => `
				<tr>
					<td>${month_name(m.month)}</td><td class="num">${money(m.fuel)}</td><td class="num">${num(m.litres, 1)}</td><td class="num">${m.fills}</td>
					<td class="num">${money(m.service)}</td><td class="num">${m.services}</td><td class="num">${money(m.fuel + m.service)}</td>
				</tr>`));
	}

	function expiry_html(rows) {
		return table([__('Vehicle'), __('Paper'), __('Valid Till'), __('Status')],
			rows.map((r) => `
				<tr data-open-vehicle="${esc(r.vehicle)}" style="cursor:pointer">
					<td>${esc(r.vehicle)}</td><td>${__(r.document)}</td><td>${day(r.date)}</td>
					<td>${r.days < 0
						? `<span class="indicator-pill red">${__('Expired {0} days ago', [-r.days])}</span>`
						: `<span class="indicator-pill orange">${__('{0} days left', [r.days])}</span>`}</td>
				</tr>`));
	}

	function papers(r) {
		const photos = r.photos.map((url, i) => `<a href="${esc(encodeURI(url))}" target="_blank" rel="noopener">${__('Photo {0}', [i + 1])}</a>`);
		const bills = r.invoices.map((pi) => `<a href="/app/purchase-invoice/${encodeURIComponent(pi)}">${esc(pi)}</a>`);
		return [...photos, ...bills].map((x) => `<div class="nw">${x}</div>`).join('') || '—';
	}

	// A heading given as [text] is a number column
	function table(heads, rows) {
		const th = heads.map((h) => (Array.isArray(h) ? `<th class="num">${h[0]}</th>` : `<th>${h}</th>`)).join('');
		return `<div class="ved-box ved-scroll"><table class="ved-table"><thead><tr>${th}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
	}

	function empty(text) {
		return `<div class="ved-box ved-empty">${text}</div>`;
	}

	$body.on('click', '[data-view]', function () {
		VIEW = $(this).data('view');
		render();
		if ($(this).is('[data-jump]')) $body.find('.ved-bar')[0].scrollIntoView({ block: 'center', behavior: 'smooth' });
	});
	$body.on('click', '[data-type]', function () {
		TYPE = String($(this).attr('data-type'));
		if (f.vehicle.get_value()) f.vehicle.set_value(''); // its change event draws the page
		else render();
	});
	$body.on('click', '[data-all]', () => f.vehicle.set_value(''));
	$body.on('click', 'a', (e) => e.stopPropagation());
	$body.on('click', '[data-log]', function () {
		frappe.set_route('Form', 'BDF Vehicle Log', String($(this).attr('data-log')));
	});
	$body.on('click', '[data-vehicle]', function () {
		VIEW = 'vehicle';
		f.vehicle.set_value(String($(this).attr('data-vehicle')));
		window.scrollTo({ top: 0, behavior: 'smooth' });
	});
	$body.on('keydown', '.ved-card', function (e) {
		if (e.key === 'Enter') $(this).click();
	});
	$body.on('click', 'tr[data-open-vehicle]', function () {
		frappe.set_route('Form', 'Vehicle', String($(this).attr('data-open-vehicle')));
	});

	set_dates(range('Last 3 Months')).then(load);
};
