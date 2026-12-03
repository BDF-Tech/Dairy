// Copyright (c) 2026, BDF and contributors
frappe.ui.form.on('License and Agreement', {
	setup(frm) {
		frm.set_query('party_type', () => ({
			filters: { name: ['in', ['Customer', 'Supplier', 'Employee']] },
		}));
	},
	refresh(frm) {
		frm.add_custom_button(__('License Dashboard'), () => frappe.set_route('customer-license-dashboard'));
	},
	party_type(frm) {
		frm.set_value('party', '');
	},
});
