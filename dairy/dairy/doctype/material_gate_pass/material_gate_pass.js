// Toggle Trip Type vs Tanker Direction based on Gate Pass Type.
// Done in code so it never depends on cached doctype meta / mandatory_depends_on.
function apply_tanker_logic(frm) {
    const is_tanker = frm.doc.gate_pass_type === 'Tanker';
    frm.toggle_display('trip_type', !is_tanker);
    frm.toggle_reqd('trip_type', !is_tanker);
    frm.toggle_display('tanker_direction', is_tanker);
    frm.toggle_reqd('tanker_direction', is_tanker);
}

frappe.ui.form.on('Material Gate Pass', {

    setup: function(frm) {
        frm.set_query('vehicle_number', function() {
            if (frm.doc.gate_pass_type === 'Tanker') {
                return { filters: { custom_type: 'Tanker' } };
            }
            return {};
        });
    },

    refresh: function(frm) {
        apply_tanker_logic(frm);

        if (frm.doc.docstatus !== 1) return;

        const status = frm.doc.status;
        const isReturn = frm.doc.trip_type === 'Return Trip';

        if (status === 'Draft' || status === 'Checked Out') {
            frm.add_custom_button(__('Mark In Transit'), function() {
                frm.set_value('status', 'In Transit');
                frm.save();
            }, __('Actions'));
        }

        if (isReturn && (status === 'In Transit' || status === 'Checked Out')) {
            frm.add_custom_button(__('Mark Returned'), function() {
                frm.set_value('status', 'Returned');
                frm.set_value('return_checked_in_time', frappe.datetime.now_datetime());
                frm.save();
            }, __('Actions'));
        }

        if (status !== 'Completed' && status !== 'Rejected') {
            frm.add_custom_button(__('Mark Completed'), function() {
                frm.set_value('status', 'Completed');
                frm.save();
            }, __('Actions'));
        }
    },

    gate_pass_type: function(frm) {
        frm.set_value('supplier', '');
        frm.set_value('supplier_name', '');
        frm.set_value('purchase_order', '');
        frm.set_value('from_location', '');
        frm.set_value('to_location', '');
        frm.set_value('to_warehouse', '');
        // clear vehicle so a previously chosen non-tanker vehicle can't survive the filter change
        frm.set_value('vehicle_number', '');
        if (frm.doc.gate_pass_type === 'Tanker') {
            frm.set_value('trip_type', '');
        } else {
            frm.set_value('tanker_direction', '');
        }
        apply_tanker_logic(frm);
    },

    trip_type: function(frm) {
        if (frm.doc.trip_type === 'One Way') {
            frm.set_value('return_items', []);
            frm.set_value('return_security_guard', '');
            frm.set_value('return_checked_in_time', '');
            frm.set_value('return_accepted_by', '');
            frm.set_value('return_verified_by', '');
            frm.set_value('return_remarks', '');
        }
    },

    onload: function(frm) {
        apply_tanker_logic(frm);
        if (frm.is_new()) {
            if (!frm.doc.company) {
                frm.set_value('company', frappe.defaults.get_default('company'));
            }
            frm.set_value('checked_out_time', frappe.datetime.now_datetime());
        }
    },
});
