// Copyright (c) 2026, BDF and contributors
frappe.ui.form.on('License and Agreement', {
	setup(frm) {
		frm.set_query('party_type', () => ({
			filters: { name: ['in', ['Customer', 'Supplier', 'Employee']] },
		}));
	},
	refresh(frm) {
		frm.add_custom_button(__('License Dashboard'), () => frappe.set_route('customer-license-dashboard'));
		show_documents_preview(frm);
	},
	party_type(frm) {
		frm.set_value('party', '');
	},
	title: show_documents_preview,
	license_type: show_documents_preview,
	document_number: show_documents_preview,
	expiry_date: show_documents_preview,
});

frappe.ui.form.on('License and Agreement Document', {
	file(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.file && !row.document_title) {
			const name = file_name(row.file).replace(/\.[^.]+$/, '');
			frappe.model.set_value(cdt, cdn, 'document_title', name);
		}
		show_documents_preview(frm);
	},
	document_title: show_documents_preview,
	documents_remove: show_documents_preview,
	documents_move: show_documents_preview,
});

// Below the Documents table: one line about the record, then a card per file (first open, rest collapsed)
function show_documents_preview(frm) {
	const $wrapper = frm.get_field('documents_preview').$wrapper;
	const rows = (frm.doc.documents || []).filter((d) => d.file);
	if (!rows.length) {
		$wrapper.empty();
		return;
	}

	let $box = $wrapper.children('.la-docs');
	if (!$box.length || $box.data('docname') !== frm.docname) {
		$box = $('<div class="la-docs"><div class="la-summary"></div><div class="la-cards"></div></div>').data('docname', frm.docname);
		$wrapper.empty().append($box);
	}
	$box.find('.la-summary').html(summary_html(frm));

	// Cards of unchanged files are kept, so a PDF does not reload on every edit
	const $cards = $box.find('.la-cards');
	const first_render = !$cards.children().length;
	const old = $cards.children().get();
	rows.forEach((row, i) => {
		const found = old.findIndex((el) => $(el).data('url') === row.file);
		const card = found >= 0 ? old.splice(found, 1)[0] : make_card(row.file, first_render && i === 0);
		$(card).find('.la-title').text(row.document_title || __('Untitled'));
		const at = $cards.children().get(i);
		if (at !== card) {
			at ? $(at).before(card) : $cards.append(card);
		}
	});
	old.forEach((el) => el.remove());
}

function make_card(url, open) {
	const link = /^(\/|https?:\/\/)/i.test(url)
		? `<a class="btn btn-default btn-xs" href="${file_href(url)}" target="_blank" rel="noopener">${__('Open')}</a>`
		: '';
	const $card = $(`
		<details style="border:1px solid var(--border-color);border-radius:var(--border-radius-md);overflow:hidden;margin-bottom:var(--margin-sm)">
			<summary style="display:flex;gap:12px;align-items:center;padding:12px 16px;background:var(--subtle-fg);cursor:pointer">
				<span class="la-arrow">${frappe.utils.icon('right', 'sm')}</span>
				<div style="flex:1;min-width:0;overflow-wrap:anywhere">
					<div class="la-title" style="font-size:var(--text-lg);font-weight:600;color:var(--heading-color)"></div>
					<div class="text-muted small">${frappe.utils.escape_html(file_name(url))}</div>
				</div>
				${link}
			</summary>
			<div class="la-body" style="text-align:center;background:var(--fg-color);border-top:1px solid var(--border-color)"></div>
		</details>`).data('url', url);

	// The file is loaded only when its card is opened
	const sync = () => {
		const is_open = $card.prop('open');
		$card.find('.la-arrow').html(frappe.utils.icon(is_open ? 'down' : 'right', 'sm'));
		const $body = $card.find('.la-body');
		if (is_open && !$body.children().length) $body.html(preview_body(url));
	};
	$card.on('toggle', sync).prop('open', !!open);
	sync();
	return $card.get(0);
}

function summary_html(frm) {
	const esc = (v) => frappe.utils.escape_html(v || '');
	const { title, license_type, document_number, expiry_date } = frm.doc;
	const details = [title, license_type, document_number && __('No. {0}', [document_number])].filter(Boolean).map(esc).join(' &middot; ');

	let expiry = '';
	if (expiry_date) {
		// Same colours as the License & Agreement Dashboard
		const today = frappe.datetime.get_today();
		const color = expiry_date < today ? 'red' : expiry_date <= frappe.datetime.add_months(today, 3) ? 'yellow' : 'green';
		const label = color === 'red' ? __('Expired on {0}') : __('Valid till {0}');
		expiry = `<span class="indicator-pill ${color}">${label.replace('{0}', frappe.datetime.str_to_user(expiry_date))}</span>`;
	}
	return `<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;margin-bottom:var(--margin-sm)">
		<div class="text-muted" style="overflow-wrap:anywhere">${details}</div>${expiry}</div>`;
}

function file_name(url) {
	return url.split('?')[0].split('/').pop();
}

function file_href(url) {
	return frappe.utils.escape_html(url.replace(/#/g, '%23'));
}

function preview_body(url) {
	const ext = file_name(url).split('.').pop().toLowerCase();
	const is_site_file = /^\/(private\/)?files\//.test(url);
	if (is_site_file && ext === 'pdf') {
		return `<iframe src="${file_href(url)}" title="${__('Preview')}" style="width:100%;height:600px;border:0;display:block"></iframe>`;
	}
	if (is_site_file && ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp'].includes(ext)) {
		return `<img src="${file_href(url)}" alt="${__('Preview')}" style="max-width:100%;max-height:600px;padding:12px">`;
	}
	return `<div class="text-muted" style="padding:32px">${__('Preview is available for PDF and image files only.')}</div>`;
}
