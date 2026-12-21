frappe.pages['customer-asset-dashboard'].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __('Customer Asset Dashboard'),
		single_column: true,
	});

	const METHOD = 'dairy.dairy.page.customer_asset_dashboard.customer_asset_dashboard.get_asset_overview';
	const ISSUES = {
		'Same Serial': { color: 'red', label: __('Same Serial Twice'), hint: __('one serial on two rows') },
		'No Serial':   { color: 'orange', label: __('No Serial Number'), hint: __('coolers and fridges only') },
		'Wrong Date':  { color: 'yellow', label: __('Wrong Date'), hint: __('year before 2000') },
	};
	const esc = (v) => frappe.utils.escape_html(String(v === null || v === undefined ? '' : v));
	const sum = (rows, key) => rows.reduce((t, r) => t + (r[key] || 0), 0);
	const uniq = (rows, key) => [...new Set(rows.map((r) => r[key]).filter(Boolean))];
	const money = (v) => format_currency(v);

	if (!$('#cad-styles').length) {
		$(`<style id="cad-styles">
		.cad { padding:15px 0 30px; }
		.cad-kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-bottom:20px; }
		.cad-box { background:var(--card-bg); border:1px solid var(--border-color); border-radius:var(--border-radius-md); box-shadow:var(--card-shadow); }
		.cad-kpi { padding:14px; }
		.cad-kpi[data-issue] { cursor:pointer; }
		.cad-kpi[data-issue]:hover { border-color:var(--gray-400); }
		.cad-kpi.active { border-color:var(--primary); box-shadow:0 0 0 1px var(--primary); }
		.cad-kpi .t { display:flex; align-items:center; gap:6px; font-size:var(--text-xs); color:var(--text-muted); }
		.cad-kpi .n { font-size:var(--text-2xl); font-weight:600; color:var(--text-color); margin-top:6px; font-variant-numeric:tabular-nums; }
		.cad-kpi .s { font-size:var(--text-xs); color:var(--text-muted); }
		.cad-dot { width:8px; height:8px; border-radius:50%; }
		.cad-bar { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; margin-bottom:12px; color:var(--text-muted); font-size:var(--text-sm); }
		.cad-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(320px,1fr)); gap:12px; align-items:start; }
		.cad-card { overflow:hidden; }
		.cad-head { display:flex; justify-content:space-between; gap:10px; padding:12px 14px; background:var(--subtle-fg); border-bottom:1px solid var(--border-color); cursor:pointer; }
		.cad-name { font-weight:600; color:var(--text-color); }
		.cad-sub { font-size:var(--text-xs); color:var(--text-muted); overflow-wrap:anywhere; }
		.cad-item { display:flex; justify-content:space-between; gap:10px; padding:8px 14px; border-bottom:1px solid var(--border-color); font-size:var(--text-sm); color:var(--text-color); }
		.cad-item:last-child { border-bottom:0; }
		.cad-item .q { font-variant-numeric:tabular-nums; white-space:nowrap; }
		.cad .indicator-pill { white-space:nowrap; margin:2px 4px 0 0; }
		.cad-scroll { overflow:auto; }
		.cad-table { width:100%; font-size:var(--text-sm); color:var(--text-color); }
		.cad-table th { padding:10px 12px; font-weight:500; color:var(--text-muted); background:var(--subtle-fg); border-bottom:1px solid var(--border-color); white-space:nowrap; }
		.cad-table td { padding:9px 12px; border-bottom:1px solid var(--border-color); vertical-align:top; }
		.cad-table tr:last-child td { border-bottom:0; }
		.cad-table tbody tr { cursor:pointer; }
		.cad-table tbody tr:hover { background:var(--highlight-color); }
		.cad-table .num { text-align:right; font-variant-numeric:tabular-nums; }
		.cad-empty { padding:60px 20px; text-align:center; color:var(--text-muted); }
		</style>`).appendTo('head');
	}

	const f = {
		kind: page.add_field({
			fieldname: 'kind', label: __('Show'), fieldtype: 'Select',
			options: [
				{ value: '', label: __('Assets and Branding') },
				{ value: 'Asset', label: __('Assets') },
				{ value: 'Branding', label: __('Branding Material') },
			],
			change: () => render(),
		}),
		search: page.add_field({ fieldname: 'search', label: __('Search customer / asset / serial'), fieldtype: 'Data', change: () => render() }),
		type: page.add_field({ fieldname: 'type', label: __('Asset Type'), fieldtype: 'Select', options: '', change: () => render() }),
		group: page.add_field({
			fieldname: 'customer_group', label: __('Customer Group'), fieldtype: 'MultiSelectList',
			get_data: (txt) => frappe.db.get_link_options('Customer Group', txt),
			change: () => render(),
		}),
		route: page.add_field({ fieldname: 'route', label: __('Route'), fieldtype: 'Link', options: 'Route Master', change: () => render() }),
		disabled: page.add_field({ fieldname: 'include_disabled', label: __('Include disabled customers'), fieldtype: 'Check', change: () => load() }),
	};
	f.search.$input.on('input', frappe.utils.debounce(() => render(), 250));
	page.set_primary_action(__('Refresh'), () => load(), 'refresh');

	let DATA = [];
	let ASSETS_HIDDEN = false;
	let VIEW = 'customer';
	let ISSUE = '';

	const $body = $(`
		<div class="cad">
			<div class="cad-note alert alert-warning" style="display:none">${__('Your role cannot see the Asset Details table on Customer, so only branding material is shown.')}</div>
			<div class="cad-kpis"></div>
			<div class="cad-bar">
				<div class="cad-count"></div>
				<div class="btn-group btn-group-sm">
					<button class="btn btn-default" data-view="customer">${__('By Customer')}</button>
					<button class="btn btn-default" data-view="type">${__('By Asset Type')}</button>
					<button class="btn btn-default" data-view="list">${__('List')}</button>
				</div>
			</div>
			<div class="cad-content"></div>
		</div>`).appendTo(page.body);

	function load() {
		$body.find('.cad-content').html(empty(__('Loading…')));
		frappe.call({
			method: METHOD,
			args: { include_disabled: f.disabled.get_value() ? 1 : 0 },
			callback: (r) => {
				DATA = (r.message || {}).rows || [];
				ASSETS_HIDDEN = !!(r.message || {}).assets_hidden;
				const types = uniq(DATA, 'type').sort();
				const current = f.type.get_value();
				f.type.df.options = ['', ...types].join('\n');
				f.type.refresh();
				f.type.set_value(types.includes(current) ? current : '');
				render();
			},
			error: () => $body.find('.cad-content').html(empty(__('Could not load. Click Refresh to try again.'))),
		});
	}

	// Everything except the problem cards; those cards count this set
	function base_rows() {
		const q = (f.search.get_value() || '').toLowerCase().trim();
		const kind = f.kind.get_value();
		const type = f.type.get_value();
		const groups = f.group.get_value() || [];
		const route = f.route.get_value();
		return DATA.filter((r) =>
			(!kind || r.kind === kind) &&
			(!type || r.type === type) &&
			(!groups.length || groups.includes(r.customer_group)) &&
			(!route || r.route === route) &&
			(!q || `${r.customer} ${r.customer_name} ${r.type} ${r.name} ${r.details}`.toLowerCase().includes(q)));
	}

	function render() {
		const base = base_rows();
		$body.find('.cad-note').toggle(ASSETS_HIDDEN);
		render_kpis(base);
		const rows = ISSUE ? base.filter((r) => r.issues.includes(ISSUE)) : base;
		$body.find('[data-view]').each(function () {
			$(this).toggleClass('active', $(this).data('view') === VIEW);
		});
		$body.find('.cad-count').text(__('{0} entries at {1} customers', [rows.length, uniq(rows, 'customer').length]));
		const views = { customer: customer_html, type: type_html, list: list_html };
		$body.find('.cad-content').html(rows.length ? views[VIEW](rows) : empty(__('Nothing matches these filters')));
	}

	function render_kpis(rows) {
		const big = rows.filter((r) => ['VISI Cooler', 'Deep Fridge'].includes(r.type));
		const totals = [
			[__('Customers'), uniq(rows, 'customer').length, __('with assets or branding')],
			[__('Total Assets'), sum(rows, 'qty'), __('pieces placed')],
			[__('Coolers and Fridges'), sum(big, 'qty'), __('VISI Cooler + Deep Fridge')],
			[__('Branding Value'), money(sum(rows, 'value')), __('from Branding Material')],
		].map(([t, n, s]) => `
			<div class="cad-box cad-kpi"><div class="t">${t}</div><div class="n">${n}</div><div class="s">${s}</div></div>`);
		const problems = Object.entries(ISSUES).map(([key, i]) => `
			<div class="cad-box cad-kpi${ISSUE === key ? ' active' : ''}" data-issue="${key}" title="${__('Click to see only these')}">
				<div class="t"><span class="cad-dot" style="background:var(--${i.color}-500)"></span>${i.label}</div>
				<div class="n">${rows.filter((r) => r.issues.includes(key)).length}</div><div class="s">${i.hint}</div>
			</div>`);
		$body.find('.cad-kpis').html([...totals, ...problems].join(''));
	}

	function date(r) {
		if (!r.date) return '';
		return r.issues.includes('Wrong Date') ? esc(r.date) : frappe.datetime.str_to_user(r.date);
	}

	function amount(r) {
		return r.kind === 'Branding' ? money(r.value) : r.qty;
	}

	function pills(r) {
		return r.issues.map((i) => {
			const text = i === 'Same Serial' ? __('Same serial at {0}', [r.also_at.join(', ')]) : ISSUES[i].label;
			return `<span class="indicator-pill ${ISSUES[i].color}">${esc(text)}</span>`;
		}).join('');
	}

	function customer_html(rows) {
		return `<div class="cad-grid">${uniq(rows, 'customer').map((id) => {
			const list = rows.filter((r) => r.customer === id);
			const c = list[0];
			const info = [id, c.customer_group, c.route, c.disabled && __('Disabled')].filter(Boolean).map(esc).join(' &middot; ');
			const pieces = sum(list, 'qty');
			return `
				<div class="cad-box cad-card">
					<div class="cad-head" data-customer="${esc(id)}" title="${__('Open customer')}">
						<div style="min-width:0"><div class="cad-name">${esc(c.customer_name)}</div><div class="cad-sub">${info}</div></div>
						${pieces ? `<div class="cad-sub" style="white-space:nowrap">${__('{0} pieces', [pieces])}</div>` : ''}
					</div>
					${list.map((r) => `
						<div class="cad-item">
							<div style="min-width:0">
								<div>${esc(r.name || r.type)}</div>
								<div class="cad-sub">${[esc(r.details), date(r)].filter(Boolean).join(' &middot; ')}</div>${pills(r)}
							</div>
							<div class="q">${r.kind === 'Branding' ? '' : '&times; '}${amount(r)}</div>
						</div>`).join('')}
				</div>`;
		}).join('')}</div>`;
	}

	function type_html(rows) {
		const types = uniq(rows, 'type').map((type) => {
			const list = rows.filter((r) => r.type === type);
			return { type, list, qty: sum(list, 'qty'), value: sum(list, 'value') };
		}).sort((a, b) => b.qty - a.qty);
		return table(
			[__('Asset Type'), [__('Pieces')], [__('Customers')], [__('Entries')], [__('Problems')], [__('Branding Value')]],
			types.map((t) => `
				<tr data-type="${esc(t.type)}" title="${__('Click to see where these are')}">
					<td>${esc(t.type)}</td>
					<td class="num">${t.qty || '—'}</td>
					<td class="num">${uniq(t.list, 'customer').length}</td>
					<td class="num">${t.list.length}</td>
					<td class="num">${t.list.filter((r) => r.issues.length).length || '—'}</td>
					<td class="num">${t.value ? money(t.value) : '—'}</td>
				</tr>`));
	}

	function list_html(rows) {
		return table(
			[__('Customer'), __('Asset Type'), __('Name'), __('Details / Serial'), [__('Qty / Value')], __('Assigned On'), __('Problem')],
			rows.map((r) => `
				<tr data-customer="${esc(r.customer)}">
					<td>${esc(r.customer_name)}<div class="cad-sub">${esc(r.customer)}</div></td>
					<td>${esc(r.type)}</td>
					<td>${esc(r.name)}</td>
					<td>${esc(r.details) || '—'}</td>
					<td class="num">${amount(r)}</td>
					<td>${date(r) || '—'}</td>
					<td>${pills(r)}</td>
				</tr>`));
	}

	// A heading given as [text] is a number column
	function table(heads, rows) {
		const th = heads.map((h) => (Array.isArray(h) ? `<th class="num">${h[0]}</th>` : `<th>${h}</th>`)).join('');
		return `<div class="cad-box cad-scroll"><table class="cad-table"><thead><tr>${th}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
	}

	function empty(text) {
		return `<div class="cad-box cad-empty">${text}</div>`;
	}

	$body.on('click', '[data-issue]', function () {
		const key = $(this).data('issue');
		ISSUE = ISSUE === key ? '' : key;  // click again to clear
		render();
	});
	$body.on('click', '[data-view]', function () {
		VIEW = $(this).data('view');
		render();
	});
	$body.on('click', '[data-customer]', function () {
		frappe.set_route('Form', 'Customer', String($(this).data('customer')));
	});
	$body.on('click', '[data-type]', function () {
		VIEW = 'customer';
		f.type.set_value(String($(this).data('type')));
		render();
	});

	load();
};
