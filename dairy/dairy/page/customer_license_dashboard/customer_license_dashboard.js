frappe.pages['customer-license-dashboard'].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __('License & Agreement Dashboard'),
		single_column: true,
	});

	const METHOD = 'dairy.dairy.page.customer_license_dashboard.customer_license_dashboard';

	// Status -> Frappe indicator colour + section copy. Order = display order.
	const STATUS = {
		'Expired':       { color: 'red',    title: __('Expired'),                    hint: __('Has lapsed — renew immediately') },
		'Expiring Soon': { color: 'yellow', title: __('Expiring in next 3 months'),  hint: __('Start the renewal process') },
		'Valid':         { color: 'green',  title: __('Valid'),                      hint: __('More than 3 months remaining') },
		'Not Set':       { color: 'gray',   title: __('Validity not set'),           hint: __('Number recorded without an expiry date') },
	};
	const ORDER = Object.keys(STATUS);
	const esc = frappe.utils.escape_html;

	// ---------------------------------------------------------------
	// Styles — only Frappe theme variables, so light/dark both work
	// ---------------------------------------------------------------
	if ($('#cld-styles').length === 0) {
		$(`<style id="cld-styles">
		.cld { padding: var(--padding-md, 15px) 0 var(--padding-xl, 30px); }

		/* KPI number cards */
		.cld-kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:var(--margin-md,12px); margin-bottom:var(--margin-lg,20px); }
		.cld-kpi { position:relative; background:var(--card-bg); border:1px solid var(--border-color); border-radius:var(--border-radius-md); box-shadow:var(--card-shadow); padding:var(--padding-md,15px); cursor:pointer; transition:border-color .15s, box-shadow .15s; }
		.cld-kpi:hover { border-color:var(--gray-400); }
		.cld-kpi.active { border-color:var(--primary); box-shadow:0 0 0 1px var(--primary); }
		.cld-kpi-title { display:flex; align-items:center; gap:6px; font-size:var(--text-tiny,11px); font-weight:var(--weight-medium,500); color:var(--text-muted); text-transform:uppercase; letter-spacing:.4px; }
		.cld-kpi-num { font-size:var(--text-2xl,24px); font-weight:var(--weight-semibold,600); color:var(--text-color); line-height:1.2; margin-top:var(--margin-sm,8px); font-variant-numeric:tabular-nums; }
		.cld-kpi-sub { font-size:var(--text-xs,11px); color:var(--text-muted); margin-top:2px; }
		.cld-kpi-bar { height:4px; border-radius:2px; background:var(--gray-100, var(--control-bg)); margin-top:var(--margin-sm,8px); overflow:hidden; }
		.cld-kpi-bar > span { display:block; height:100%; border-radius:2px; }
		.cld-dot { width:8px; height:8px; border-radius:50%; flex-shrink:0; }

		/* toolbar */
		.cld-toolbar { display:flex; justify-content:space-between; align-items:center; gap:var(--margin-md,12px); margin-bottom:var(--margin-md,12px); flex-wrap:wrap; }
		.cld-asof { font-size:var(--text-sm,12px); color:var(--text-muted); }
		.cld-asof b { color:var(--text-color); font-weight:var(--weight-medium,500); }

		/* sections */
		.cld-section { margin-bottom:var(--margin-xl,24px); }
		.cld-section-head { display:flex; align-items:baseline; gap:10px; padding-bottom:var(--padding-sm,8px); margin-bottom:var(--margin-md,12px); border-bottom:1px solid var(--border-color); }
		.cld-section-head h5 { margin:0; font-size:var(--text-md,13px); font-weight:var(--weight-semibold,600); color:var(--text-color); display:flex; align-items:center; gap:8px; }
		.cld-section-head .cld-count { font-size:var(--text-xs,11px); color:var(--text-muted); background:var(--control-bg); border-radius:var(--border-radius-full,999px); padding:1px 8px; font-weight:var(--weight-medium,500); }
		.cld-section-head .cld-hint { font-size:var(--text-sm,12px); color:var(--text-muted); }

		/* customer cards */
		.cld-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:var(--margin-md,12px); }
		.cld-card { position:relative; display:flex; flex-direction:column; background:var(--card-bg); border:1px solid var(--border-color); border-radius:var(--border-radius-md); box-shadow:var(--card-shadow); overflow:hidden; cursor:pointer; transition:border-color .15s, box-shadow .15s, transform .15s; }
		.cld-card:hover { border-color:var(--gray-400); box-shadow:var(--shadow-md, var(--card-shadow)); }
		.cld-card::before { content:""; position:absolute; left:0; top:0; bottom:0; width:3px; background:var(--cld-accent); }
		.cld-card-body { padding:var(--padding-md,14px) var(--padding-md,14px) var(--padding-sm,10px) calc(var(--padding-md,14px) + 3px); flex:1; }
		.cld-card-head { display:flex; justify-content:space-between; align-items:flex-start; gap:8px; }
		.cld .indicator-pill { white-space:nowrap; flex-shrink:0; }
		.cld-name {font-size:var(--text-base,13px); font-weight:var(--weight-semibold,600); color:var(--text-color); line-height:1.35; }
		.cld-sub { font-size:var(--text-xs,11px); color:var(--text-muted); margin-top:2px; }
		.cld-fields { display:grid; grid-template-columns:1fr 1fr; gap:10px 12px; margin-top:var(--margin-md,12px); }
		.cld-field .k { font-size:var(--text-tiny,10.5px); color:var(--text-muted); text-transform:uppercase; letter-spacing:.3px; }
		.cld-field .v { font-size:var(--text-sm,12.5px); color:var(--text-color); font-weight:var(--weight-medium,500); margin-top:1px; font-variant-numeric:tabular-nums; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
		.cld-card-foot { display:flex; justify-content:space-between; align-items:center; gap:8px; padding:8px var(--padding-md,14px) 8px calc(var(--padding-md,14px) + 3px); border-top:1px solid var(--border-color); background:var(--subtle-fg, var(--control-bg)); font-size:var(--text-sm,12px); }
		.cld-days { font-weight:var(--weight-semibold,600); color:var(--cld-text); }
		.cld-open { color:var(--text-muted); font-size:var(--text-xs,11px); }
		.cld-card:hover .cld-open { color:var(--text-color); }
		.cld-flag { display:inline-flex; align-items:center; gap:4px; font-size:var(--text-tiny,10.5px); color:var(--text-on-orange); background:var(--bg-orange); border-radius:var(--border-radius-sm,4px); padding:0 6px; margin-left:6px; vertical-align:middle; font-weight:var(--weight-medium,500); }

		/* list view */
		.cld-table-wrap { background:var(--card-bg); border:1px solid var(--border-color); border-radius:var(--border-radius-md); box-shadow:var(--card-shadow); overflow:auto; }
		table.cld-table { width:100%; border-collapse:collapse; font-size:var(--text-sm,12.5px); }
		table.cld-table th { position:sticky; top:0; background:var(--subtle-fg, var(--card-bg)); text-align:left; font-size:var(--text-tiny,11px); font-weight:var(--weight-medium,500); color:var(--text-muted); text-transform:uppercase; letter-spacing:.3px; padding:10px 12px; border-bottom:1px solid var(--border-color); white-space:nowrap; }
		table.cld-table td { padding:10px 12px; border-bottom:1px solid var(--border-color); color:var(--text-color); white-space:nowrap; }
		table.cld-table tr:last-child td { border-bottom:none; }
		table.cld-table tbody tr { cursor:pointer; }
		table.cld-table tbody tr:hover { background:var(--highlight-color, var(--control-bg)); }
		table.cld-table .num { text-align:right; font-variant-numeric:tabular-nums; }
		table.cld-table td.first { box-shadow:inset 3px 0 0 var(--cld-accent); }

		.cld-empty { display:flex; flex-direction:column; align-items:center; justify-content:center; gap:6px; padding:60px 20px; color:var(--text-muted); font-size:var(--text-sm,12px); background:var(--card-bg); border:1px dashed var(--border-color); border-radius:var(--border-radius-md); }
		.cld-empty b { color:var(--text-color); font-size:var(--text-base,13px); font-weight:var(--weight-medium,500); }

		/* tones */
		.cld-t-red    { --cld-accent:var(--red-500);    --cld-text:var(--text-on-red); }
		.cld-t-yellow { --cld-accent:var(--yellow-500); --cld-text:var(--text-on-yellow); }
		.cld-t-green  { --cld-accent:var(--green-500);  --cld-text:var(--text-on-green); }
		.cld-t-gray   { --cld-accent:var(--gray-400);   --cld-text:var(--text-muted); }
		.cld-t-blue   { --cld-accent:var(--primary);    --cld-text:var(--text-color); }
		.cld-dot.bg, .cld-kpi-bar > span.bg { background:var(--cld-accent); }
		</style>`).appendTo('head');
	}

	// ---------------------------------------------------------------
	// Standard page filter bar
	// ---------------------------------------------------------------
	// "Show" picks the source; other filters only offer what fits that source.
	const SOURCES = {
		'Customer':            'Customer',
		'Vehicle':             'Vehicle',
		'License & Agreement': 'License and Agreement',
	};
	const f = {
		source: page.add_field({ fieldname: 'source', label: __('Show'), fieldtype: 'Select', options: ['', ...Object.keys(SOURCES)].join('\n'), change: () => on_source_change() }),
		search: page.add_field({ fieldname: 'search', label: __('Search name / number'), fieldtype: 'Data', change: () => render() }),
		status: page.add_field({ fieldname: 'status', label: __('Status'), fieldtype: 'Select', options: ['', ...ORDER].join('\n'), change: () => render() }),
		category: page.add_field({ fieldname: 'category', label: __('Category'), fieldtype: 'Select', options: '', change: () => render() }),
		doc_type: page.add_field({ fieldname: 'doc_type', label: __('Type'), fieldtype: 'Select', options: '', change: () => render() }),
		group: page.add_field({
			fieldname: 'customer_group', label: __('Customer Group'), fieldtype: 'MultiSelectList',
			get_data: (txt) => frappe.db.get_link_options('Customer Group', txt),
			change: () => render(),
		}),
		route: page.add_field({ fieldname: 'route', label: __('Route'), fieldtype: 'Link', options: 'Route Master', change: () => render() }),
		unlicensed: page.add_field({ fieldname: 'include_unlicensed', label: __('Include without number/date'), fieldtype: 'Check', change: () => load() }),
		disabled: page.add_field({ fieldname: 'include_disabled', label: __('Include disabled / not in use'), fieldtype: 'Check', change: () => load() }),
	};
	f.source.$input.find('option[value=""]').text(__('All'));
	f.search.$input.on('input', frappe.utils.debounce(() => render(), 250));

	let VIEW = 'card';
	try { VIEW = localStorage.getItem('cld-view') || 'card'; } catch (e) { /* storage blocked */ }

	page.set_primary_action(__('Refresh'), () => load(), 'refresh');
	page.set_secondary_action(__('New License / Agreement'), () => frappe.new_doc('License and Agreement'), 'add');
	page.add_menu_item(__('License and Agreement List'), () => frappe.set_route('List', 'License and Agreement'));
	page.add_menu_item(__('License Types'), () => frappe.set_route('List', 'License Type'));
	page.add_menu_item(__('Customer List'), () => frappe.set_route('List', 'Customer'));
	page.add_menu_item(__('Vehicle List'), () => frappe.set_route('List', 'Vehicle'));

	// Keep a Select's current value if it still exists in the new option list.
	function set_options(field, values) {
		const cur = field.get_value();
		field.df.options = ['', ...values].join('\n');
		field.refresh();
		field.set_value(values.includes(cur) ? cur : '');
	}

	// ---------------------------------------------------------------
	// Layout
	// ---------------------------------------------------------------
	const $body = $(`
		<div class="cld">
			<div class="cld-kpis"></div>
			<div class="cld-toolbar">
				<div class="cld-asof"></div>
				<div class="btn-group btn-group-sm cld-view" role="group">
					<button class="btn btn-default" data-view="card">${frappe.utils.icon('image-view', 'sm')} ${__('Cards')}</button>
					<button class="btn btn-default" data-view="list">${frappe.utils.icon('list', 'sm')} ${__('List')}</button>
				</div>
			</div>
			<div class="cld-content"></div>
		</div>
	`).appendTo(page.body);

	let DATA = { rows: [] };

	// ---------------------------------------------------------------
	// Data
	// ---------------------------------------------------------------
	function load() {
		$body.find('.cld-content').html(empty_state(__('Loading…')));
		frappe.call({
			method: `${METHOD}.get_license_overview`,
			args: {
				include_disabled: f.disabled.get_value() ? 1 : 0,
				include_unlicensed: f.unlicensed.get_value() ? 1 : 0,
			},
			callback: (r) => {
				DATA = r.message || { rows: [] };
				refresh_dependent_filters();
				$body.find('.cld-asof').html(
					`${__('As of')} <b>${frappe.datetime.str_to_user(DATA.today)}</b> &middot; ` +
					`${__('Expiring window until')} <b>${frappe.datetime.str_to_user(DATA.cutoff)}</b>`
				);
				render();
			},
		});
	}

	function source_rows() {
		const src = SOURCES[f.source.get_value()];
		return (DATA.rows || []).filter((r) => !src || r.ref_doctype === src);
	}

	// Type / Category options follow the chosen source; Customer Group and
	// Route only make sense for customers, Category only for the register.
	function refresh_dependent_filters() {
		const src = f.source.get_value();
		const rows = source_rows();
		const uniq = (key) => [...new Set(rows.map((r) => r[key]).filter(Boolean))].sort();
		set_options(f.doc_type, uniq('doc_type'));
		set_options(f.category, uniq('category'));

		const is_cust = src === 'Customer';
		const is_reg = src === 'License & Agreement';
		f.group.$wrapper.toggle(is_cust);
		f.route.$wrapper.toggle(is_cust);
		f.category.$wrapper.toggle(is_reg);
		f.doc_type.$wrapper.toggle(src !== 'Customer');  // customers have one type only
		if (!is_cust) { f.group.set_value([]); f.route.set_value(''); }
		if (!is_reg) f.category.set_value('');
		if (src === 'Customer') f.doc_type.set_value('');
		f.unlicensed.$wrapper.toggle(!is_reg);
	}

	function on_source_change() {
		refresh_dependent_filters();
		render();
	}

	// Search / group / route narrow the set; KPIs count this set so they
	// always agree with the filters. Status is applied on top of it.
	function base_rows() {
		const q = (f.search.get_value() || '').toLowerCase().trim();
		const groups = f.group.get_value() || [];
		const route = f.route.get_value();
		const cat = f.category.get_value();
		const typ = f.doc_type.get_value();
		return source_rows().filter((r) => {
			if (cat && r.category !== cat) return false;
			if (typ && r.doc_type !== typ) return false;
			if (groups.length && !groups.includes(r.customer_group)) return false;
			if (route && r.route !== route) return false;
			if (!q) return true;
			return `${r.ref_name} ${r.title || ''} ${r.subtitle || ''} ${r.number || ''} ${r.doc_type || ''}`.toLowerCase().includes(q);
		});
	}

	function render() {
		const rows = base_rows();
		render_kpis(rows);
		const st = f.status.get_value();
		const shown = st ? rows.filter((r) => r.status === st) : rows;
		$body.find('.cld-view .btn').removeClass('active btn-primary').addClass('btn-default')
			.filter(`[data-view="${VIEW}"]`).addClass('active');
		if (!shown.length) {
			$body.find('.cld-content').html(empty_state(__('Nothing matches these filters'), __('Try clearing a filter or include records without a number/date.')));
			return;
		}
		$body.find('.cld-content').html(VIEW === 'list' ? list_html(shown) : sections_html(shown));
	}

	// ---------------------------------------------------------------
	// KPIs
	// ---------------------------------------------------------------
	function render_kpis(rows) {
		const counts = {};
		rows.forEach((r) => { counts[r.status] = (counts[r.status] || 0) + 1; });
		const total = rows.length;
		const active = f.status.get_value() || '';
		const pct = (n) => (total ? Math.round((n / total) * 100) : 0);

		const cards = [{ key: '', color: 'blue', label: __('Total Documents'), n: total, sub: f.unlicensed.get_value() ? __('incl. without number/date') : __('with number or date on record') }]
			.concat(ORDER.map((s) => ({ key: s, color: STATUS[s].color, label: s === 'Expiring Soon' ? __('Expiring ≤ 3 Months') : __(s), n: counts[s] || 0, sub: `${pct(counts[s] || 0)}% ${__('of total')}` })));

		$body.find('.cld-kpis').html(cards.map((c) => `
			<div class="cld-kpi cld-t-${c.color}${active === c.key ? ' active' : ''}" data-status="${c.key}" title="${c.key ? __('Click to filter') : __('Click to clear status filter')}">
				<div class="cld-kpi-title"><span class="cld-dot bg"></span>${c.label}</div>
				<div class="cld-kpi-num">${c.n}</div>
				<div class="cld-kpi-sub">${c.sub}</div>
				${c.key ? `<div class="cld-kpi-bar"><span class="bg" style="width:${pct(c.n)}%"></span></div>` : ''}
			</div>`).join(''));
	}

	// ---------------------------------------------------------------
	// Card view — grouped by status
	// ---------------------------------------------------------------
	function sections_html(rows) {
		return ORDER.map((s) => {
			const list = rows.filter((r) => r.status === s);
			if (!list.length) return '';
			const meta = STATUS[s];
			return `
				<div class="cld-section">
					<div class="cld-section-head cld-t-${meta.color}">
						<h5><span class="cld-dot bg"></span>${meta.title}</h5>
						<span class="cld-count">${list.length}</span>
						<span class="cld-hint">${meta.hint}</span>
					</div>
					<div class="cld-grid">${list.map(card_html).join('')}</div>
				</div>`;
		}).join('');
	}

	function card_html(r) {
		const meta = STATUS[r.status];
		const extra = (r.extra || []).slice(0, 2).map(([k, v]) =>
			`<div class="cld-field"><div class="k">${__(k)}</div><div class="v">${esc(v || '—')}</div></div>`).join('');
		return `
			<div class="cld-card cld-t-${meta.color}" data-doctype="${esc(r.ref_doctype)}" data-name="${esc(r.ref_name)}">
				<div class="cld-card-body">
					<div class="cld-card-head">
						<div style="min-width:0">
							<div class="cld-name">${esc(r.title || r.ref_name)}</div>
							<div class="cld-sub">${esc(r.subtitle || '')}${r.disabled ? ` &middot; ${__('Disabled')}` : ''}</div>
						</div>
						<span class="indicator-pill ${meta.color}">${__(r.status)}</span>
					</div>
					<div class="cld-fields">
						<div class="cld-field"><div class="k">${__('Category')}</div><div class="v">${esc(r.category || '—')}</div></div>
						<div class="cld-field"><div class="k">${__('Type')}</div><div class="v">${esc(r.doc_type || '—')}</div></div>
						<div class="cld-field"><div class="k">${__('Number')}</div><div class="v">${r.number ? esc(r.number) : '—'}${dup_flag(r)}</div></div>
						<div class="cld-field"><div class="k">${__('Valid Till')}</div><div class="v">${r.expiry_date ? frappe.datetime.str_to_user(r.expiry_date) : '—'}</div></div>
						${extra}
					</div>
				</div>
				<div class="cld-card-foot">
					<span class="cld-days">${days_text(r)}</span>
					<span class="cld-open">${__('Open')} &rarr;</span>
				</div>
			</div>`;
	}

	// ---------------------------------------------------------------
	// List view
	// ---------------------------------------------------------------
	function list_html(rows) {
		const sorted = rows.slice().sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status));
		const d = (v) => (v ? frappe.datetime.str_to_user(v) : '—');
		return `
			<div class="cld-table-wrap">
				<table class="cld-table">
					<thead><tr>
						<th>${__('Name')}</th>
						<th>${__('Category')}</th>
						<th>${__('Type')}</th>
						<th>${__('Number')}</th>
						<th>${__('Start Date')}</th>
						<th>${__('Valid Till')}</th>
						<th class="num">${__('Days')}</th>
						<th>${__('Status')}</th>
						<th>${__('Details')}</th>
					</tr></thead>
					<tbody>${sorted.map((r) => {
						const meta = STATUS[r.status];
						const days = r.days_left === null || r.days_left === undefined ? '—' : r.days_left;
						const details = (r.extra || []).filter(([, v]) => v).map(([, v]) => esc(v)).join(' &middot; ') || '—';
						return `<tr class="cld-t-${meta.color}" data-doctype="${esc(r.ref_doctype)}" data-name="${esc(r.ref_name)}">
							<td class="first"><div style="font-weight:var(--weight-medium,500)">${esc(r.title || r.ref_name)}</div><div class="cld-sub">${esc(r.subtitle || '')}</div></td>
							<td>${esc(r.category || '—')}</td>
							<td>${esc(r.doc_type || '—')}</td>
							<td>${r.number ? esc(r.number) : '—'}${dup_flag(r)}</td>
							<td>${d(r.start_date)}</td>
							<td>${d(r.expiry_date)}</td>
							<td class="num"><span class="cld-days">${days}</span></td>
							<td><span class="indicator-pill ${meta.color}">${__(r.status)}</span></td>
							<td>${details}</td>
						</tr>`;
					}).join('')}</tbody>
				</table>
			</div>`;
	}

	// ---------------------------------------------------------------
	// Helpers
	// ---------------------------------------------------------------
	function days_text(r) {
		const d = r.days_left;
		if (d === null || d === undefined) return __('No expiry date');
		if (d < 0) return __('Expired {0} days ago', [-d]);
		if (d === 0) return __('Expires today');
		return __('{0} days remaining', [d]);
	}

	function dup_flag(r) {
		return r.duplicate ? `<span class="cld-flag" title="${__('This licence number is also used on another customer')}">${__('Duplicate')}</span>` : '';
	}

	function empty_state(title, sub) {
		return `<div class="cld-empty"><b>${title}</b>${sub ? `<span>${sub}</span>` : ''}</div>`;
	}

	// ---------------------------------------------------------------
	// Events
	// ---------------------------------------------------------------
	$body.on('click', '.cld-kpi', function () {
		const s = $(this).data('status') || '';
		f.status.set_value(f.status.get_value() === s ? '' : s);  // click again to clear
	});
	$body.on('click', '.cld-card, table.cld-table tbody tr', function () {
		frappe.set_route('Form', $(this).data('doctype'), String($(this).data('name')));
	});
	$body.on('click', '.cld-view .btn', function () {
		VIEW = $(this).data('view');
		try { localStorage.setItem('cld-view', VIEW); } catch (e) { /* storage blocked */ }
		render();
	});

	load();
};
