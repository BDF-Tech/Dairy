// Copyright (c) 2024, BDF and contributors
// For license information, please see license.txt
const BULK_MILK_SUPPLIER_GROUP = 'Bulk Milk Purchase';

frappe.ui.form.on('Tanker Inward', {
    async refresh(frm) {
        render_amount_summary(frm);
        render_bulk_summary(frm);
        add_bulk_purchase_invoice_button(frm);
        // A Bulk Inward makes its own Stock Entry and Purchase Invoice on submit
        if (frm.doc.inward_type === 'Bulk Inward') return;
        try {
            // Get linked stock entries
            const linkedStockEntriesResponse = await frappe.call({
                method: "get_linked_stock_entries",  
                doc: frm.doc
            });
  
            if (linkedStockEntriesResponse.message < 2 && frm.doc.docstatus === 1) { 
                
                const materialReceiptResponse = await frm.call({
                    method: 'get_material_receipt',
                    doc: frm.doc,
                });
                console.log(materialReceiptResponse.message)
                if (materialReceiptResponse.message > 0 && frm.doc.docstatus === 1) {
                    frm.add_custom_button('Stock Receipt To Tanker', () => {
                        frm.call({
                            method: 'material_receipt_to_tanker',
                            doc: frm.doc
                        });
                    });
                }

                frm.add_custom_button('Stock Entry To Tanker', () => {
                    frm.call({
                        method: 'material_transfer_from_dcs_to_tanker',
                        doc: frm.doc
                    });
                });
    
                frm.add_custom_button('Stock Entry To Plant', () => {
                    let diff_qty = 0;
                    (frm.doc.difference_of_dcs_and_tanker_milk_received || []).forEach(row => {
                        if (row.qty_in_kg) {
                            diff_qty += row.qty_in_kg;
                        }
                    });
                    let qty = 0;
                    if (diff_qty > 0) {
                        qty = Math.round(diff_qty * 1000) / 1000; 
                    } else if (diff_qty < 0) {
                        qty = 0;
                    }
                    
                    frm.call({
                        method: 'material_transfer_from_tanker_to_plant',
                        doc: frm.doc,
                        args: { qty: qty },
                        freeze: true,
                        freeze_message: __("Processing Stock Entry...")
                    });
                });

            }
        } catch (error) {
            console.error("Error in refresh:", error);
        }
    },
    si_fat: function(frm){
        calculate_kg_fat(frm)
    },
    si_snf: function(frm){
        calculate_kg_fat(frm)
    },
    si_qty_in_kg: function(frm){
        calculate_kg_fat(frm)
    },
    
    sr_fat: function(frm){
        calculate_kg_snf(frm)
    },
    sr_snf: function(frm){
        calculate_kg_snf(frm)
    },
    sr_qty_in_kg: function(frm){
        calculate_kg_snf(frm)
    },
    get_sales_summary(frm){
        frm.call({
            method: 'get_sales_summary',
            doc: frm.doc,
            callback: function(response){
                frm.refresh_field('milk_sales_summary')
            }
        })
    },
    get_cp_tanker_inwards(frm) {
        open_cp_tanker_inward_dialog(frm);
    },
    cp_collection(frm) {
        if (frm.doc.cp_collection && (frm.doc.milk_received_from_cp_tanker || []).length) {
            frm.clear_table("milk_received_from_cp_tanker");
            frm.refresh_field("milk_received_from_cp_tanker");
            calculate_cp_tanker_totals(frm);
        }
    },
    setup(frm){
        frm.set_query('supplier', function(){
            return {
                filters: {
                    supplier_group: BULK_MILK_SUPPLIER_GROUP,
                    disabled: 0
                }
            }
        })
        frm.set_query('item_code', 'bulk_inward_items', function(){
            return { filters: { is_stock_item: 1, is_purchase_item: 1, disabled: 0, stock_uom: ['in', ['Kg', 'Litre']] } }
        })
        frm.set_query('warehouse', 'bulk_inward_items', function(){
            return { filters: { is_group: 0, disabled: 0 } }
        })
        frm.set_query('dcs', 'milk_received_from_tanker', function(){
            return {
                filters: {
                    name: frm.doc.dcs
                }
            }
        })
        frm.set_query('tanker_id', 'milk_received_from_cp_tanker', function(){
            return {
                filters: {
                    docstatus: 1,
                    cp_collection: 1,
                    plant_warehouse: frm.doc.dcs
                }
            }
        })
    },
    before_save(frm){
        set_tanker_inward_date(frm);
    },
    before_submit(frm){
        set_tanker_inward_date(frm);
    },
    inward_type(frm) {
        render_bulk_summary(frm);
        if (frm.doc.inward_type === 'Bulk Inward' && !frm.doc.tanker_inward_date) {
            frm.set_value('tanker_inward_date', frappe.datetime.get_today());
        }
    },
    from_date: function(frm) {
        if(frm.doc.from_date && frm.doc.to_date && frm.doc.from_shift && frm.doc.to_shift && frm.doc.milk_type && frm.doc.dcs){
            get_milk_entry_data(frm);
        }
    },
    to_date: function(frm) {
        if(frm.doc.from_date && frm.doc.to_date && frm.doc.from_shift && frm.doc.to_shift && frm.doc.milk_type && frm.doc.dcs){
            get_milk_entry_data(frm);
        }
    },
    from_shift: function(frm) {
        if(frm.doc.from_date && frm.doc.to_date && frm.doc.from_shift && frm.doc.to_shift && frm.doc.milk_type && frm.doc.dcs){
            get_milk_entry_data(frm);
        }
    },
    to_shift: function(frm) {
        if(frm.doc.from_date && frm.doc.to_date && frm.doc.from_shift && frm.doc.to_shift && frm.doc.milk_type && frm.doc.dcs){
            get_milk_entry_data(frm);
        }
    },
    milk_type: function(frm) {
        if(frm.doc.from_date && frm.doc.to_date && frm.doc.from_shift && frm.doc.to_shift && frm.doc.milk_type && frm.doc.dcs){
            get_milk_entry_data(frm);
        }
    },
    dcs: function(frm) {
        if(frm.doc.from_date && frm.doc.to_date && frm.doc.from_shift && frm.doc.to_shift && frm.doc.milk_type && frm.doc.dcs){
            get_milk_entry_data(frm);
        }
    },
    quantity_of_sales_lit: function(frm){
        frm.set_value('quantity_of_sales_kg', frm.doc.quantity_of_sales_lit * 1.03)
    }
});

// Own Collection: Tanker Inward Date is always today.
// Bulk Inward: the user picks it, as it becomes the Purchase Invoice date.
function set_tanker_inward_date(frm) {
    if (frm.doc.inward_type === 'Bulk Inward') {
        if (!frm.doc.tanker_inward_date) {
            frm.set_value('tanker_inward_date', frappe.datetime.get_today());
        }
        return;
    }
    const today = new Date();
    const formattedDate = today.toISOString().split('T')[0];
    frm.set_value('tanker_inward_date', formattedDate)
}

// Same sums as calculate_bulk_inward in tanker_inward.py, which works them out again on save
const BULK_FIELDS = ['qty_in_kg', 'qty_in_litre', 'fat', 'snf', 'kg_fat', 'kg_snf', 'amount'];

function calculate_bulk_row(frm, cdt, cdn) {
    const row = locals[cdt][cdn];
    ['bill', 'received'].forEach(stage => {
        const kg = flt(row[`${stage}_qty_in_kg`], 3);
        const litre = flt(kg_to_litre(kg), 3);
        row[`${stage}_qty_in_litre`] = litre;
        row[`${stage}_kg_fat`] = flt(kg * flt(row[`${stage}_fat`]) / 100, 3);
        row[`${stage}_kg_snf`] = flt(kg * flt(row[`${stage}_snf`]) / 100, 3);
        row[`${stage}_amount`] = flt((row.rate_per === 'Litre' ? litre : kg) * flt(row.rate), 2);
    });
    BULK_FIELDS.forEach(field => {
        row[`diff_${field}`] = flt(flt(row[`received_${field}`]) - flt(row[`bill_${field}`]), 3);
    });
    frm.refresh_field('bulk_inward_items');
    render_bulk_summary(frm);
}

const bulk_item_events = {
    item_code: (frm) => render_bulk_summary(frm),
    bulk_inward_items_remove: (frm) => render_bulk_summary(frm),
    bill_qty_in_litre: (frm, cdt, cdn) => set_bulk_kg(frm, cdt, cdn, 'bill'),
    received_qty_in_litre: (frm, cdt, cdn) => set_bulk_kg(frm, cdt, cdn, 'received')
};
['rate', 'rate_per', 'bill_qty_in_kg', 'bill_fat', 'bill_snf', 'received_qty_in_kg', 'received_fat', 'received_snf']
    .forEach(field => { bulk_item_events[field] = calculate_bulk_row; });
frappe.ui.form.on('Tanker Inward Bulk Item', bulk_item_events);

// KG is the base: a typed Litre is turned into KG
function set_bulk_kg(frm, cdt, cdn, stage) {
    const row = locals[cdt][cdn];
    row[`${stage}_qty_in_kg`] = flt(flt(row[`${stage}_qty_in_litre`]) * 1.03, 3);
    calculate_bulk_row(frm, cdt, cdn);
}

function render_bulk_summary(frm) {
    const field = frm.get_field('bulk_summary');
    if (!field) return;
    const items = frm.doc.inward_type === 'Bulk Inward' ? (frm.doc.bulk_inward_items || []) : [];
    if (!items.length) {
        field.$wrapper.html('');
        return;
    }
    const money = (value) => format_currency(value, frappe.defaults.get_default('currency'), 2);
    const line = (name, span, label, v, signed) => {
        const cell = (value, precision) => {
            const colour = signed && value < 0 ? 'color: var(--red-600);' : signed && value > 0 ? 'color: var(--green-600);' : '';
            return `<td class="text-right" style="${colour}">${precision === 'money' ? money(value) : format_number(value, null, precision)}</td>`;
        };
        return `<tr style="${signed ? 'font-weight: 600;' : ''}">
            ${span ? `<td rowspan="3" style="vertical-align: middle;">${name}</td>` : ''}
            <td>${label}</td>
            ${cell(v.qty_in_kg, 2)}${cell(v.qty_in_litre, 2)}${cell(v.fat, 2)}${cell(v.snf, 2)}
            ${cell(v.kg_fat, 3)}${cell(v.kg_snf, 3)}${cell(v.amount, 'money')}
        </tr>`;
    };
    const group = (name, bill, received) => {
        const diff = {};
        BULK_FIELDS.forEach(f => { diff[f] = flt(received[f] - bill[f], 3); });
        return line(name, true, __('As Per Bill'), bill) + line(name, false, __('Received'), received)
            + line(name, false, __('Difference'), diff, true);
    };
    const pick = (row, stage) => Object.fromEntries(BULK_FIELDS.map(f => [f, flt(row[`${stage}_${f}`])]));
    const total = (stage) => {
        const t = Object.fromEntries(BULK_FIELDS.map(f => [f, items.reduce((sum, row) => sum + flt(row[`${stage}_${f}`]), 0)]));
        t.fat = t.qty_in_kg ? t.kg_fat / t.qty_in_kg * 100 : 0;
        t.snf = t.qty_in_kg ? t.kg_snf / t.qty_in_kg * 100 : 0;
        return t;
    };
    let body = items.map(row =>
        group(frappe.utils.escape_html(row.item_name || row.item_code || ''), pick(row, 'bill'), pick(row, 'received'))).join('');
    if (items.length > 1) body += group(`<b>${__('Total')}</b>`, total('bill'), total('received'));
    const heads = ['KG', 'Litre', 'FAT %', 'SNF %', 'KG FAT', 'KG SNF', 'Amount'];
    field.$wrapper.html(`<div style="overflow-x: auto;">
        <table class="table table-bordered table-sm" style="margin-bottom: 6px;">
            <thead><tr><th>${__('Item')}</th><th></th>${heads.map(h => `<th class="text-right">${__(h)}</th>`).join('')}</tr></thead>
            <tbody>${body}</tbody>
        </table></div>`);
}

// Only when the draft Purchase Invoice made on submit was deleted
function add_bulk_purchase_invoice_button(frm) {
    if (frm.doc.docstatus !== 1 || frm.doc.inward_type !== 'Bulk Inward' || frm.doc.purchase_invoice
        || !(frm.doc.bulk_inward_items || []).length || !frappe.model.can_create('Purchase Invoice')) return;
    frm.add_custom_button(__('Create Purchase Invoice'), () => {
        frm.call({ method: 'make_bulk_purchase_invoice', doc: frm.doc, freeze: true }).then(() => frm.reload_doc());
    });
}

function get_milk_entry_data(frm) {
    if (frm.doc.inward_type === 'Bulk Inward') return;
    frm.call({
        method: 'get_milk_entry_data',
        doc: frm.doc,
        callback: function() {
            calculate_final_totals(frm); // 👈 ADD THIS
        }
    });
}



frappe.ui.form.on('Milk Received From Tanker', {
    qty_in_kg: function(frm, cdt, cdn) {
        set_row_litre_and_kg_values(frm, cdt, cdn, 'qty_in_liter', 'milk_received_from_tanker');
    },

    fat: function(frm, cdt, cdn) {
        set_row_litre_and_kg_values(frm, cdt, cdn, 'qty_in_liter', 'milk_received_from_tanker');
    },

    snf: function(frm, cdt, cdn) {
        set_row_litre_and_kg_values(frm, cdt, cdn, 'qty_in_liter', 'milk_received_from_tanker');
    },

    milk_received_from_tanker_add(frm, cdt, cdn) {
        frappe.model.set_value(cdt, cdn, 'dcs', frm.doc.dcs);
    }
});

// All calculations are on KG; litre is display only
function kg_to_litre(kg) {
    const KG_PER_LITRE = 1.03;
    return flt(kg) / KG_PER_LITRE;
}

async function set_row_litre_and_kg_values(frm, cdt, cdn, litre_field, table_field) {
    const row = frappe.get_doc(cdt, cdn);
    const kg = flt(row.qty_in_kg);
    await frappe.model.set_value(cdt, cdn, {
        [litre_field]: kg_to_litre(kg),
        kg_fat: (kg * flt(row.fat)) / 100,
        kg_snf: (kg * flt(row.snf)) / 100
    });
    frm.refresh_field(table_field);
}

frappe.ui.form.on('Other Inward', {
    qty_in_kg: async function(frm, cdt, cdn) {
        await set_row_litre_and_kg_values(frm, cdt, cdn, 'qty_in_litre', 'milk_received_from_cp_tanker');
        calculate_cp_tanker_totals(frm);
    },
    fat: async function(frm, cdt, cdn) {
        await set_row_litre_and_kg_values(frm, cdt, cdn, 'qty_in_litre', 'milk_received_from_cp_tanker');
        calculate_cp_tanker_totals(frm);
    },
    snf: async function(frm, cdt, cdn) {
        await set_row_litre_and_kg_values(frm, cdt, cdn, 'qty_in_litre', 'milk_received_from_cp_tanker');
        calculate_cp_tanker_totals(frm);
    },
    kg_fat: function(frm) {
        calculate_cp_tanker_totals(frm);
    },
    kg_snf: function(frm) {
        calculate_cp_tanker_totals(frm);
    },
    milk_received_from_cp_tanker_remove: function(frm) {
        calculate_cp_tanker_totals(frm);
    }
});

function open_cp_tanker_inward_dialog(frm) {
    if (!frm.doc.dcs || !frm.doc.milk_type) {
        frappe.msgprint(__("Please select DCS and Milk Type first."));
        return;
    }

    let load_cp_tanker_inwards;
    const dialog = new frappe.ui.Dialog({
        title: __("Get CP Tanker Inwards"),
        size: "extra-large",
        fields: [
            {
                fieldname: "from_date",
                fieldtype: "Date",
                label: __("From Date"),
                default: frm.doc.from_date,
                reqd: 1,
                onchange: () => load_cp_tanker_inwards && load_cp_tanker_inwards()
            },
            { fieldtype: "Column Break" },
            {
                fieldname: "to_date",
                fieldtype: "Date",
                label: __("To Date"),
                default: frm.doc.to_date,
                reqd: 1,
                onchange: () => load_cp_tanker_inwards && load_cp_tanker_inwards()
            },
            { fieldtype: "Column Break" },
            {
                fieldname: "cp_warehouses",
                fieldtype: "MultiSelectList",
                label: __("CP Warehouse"),
                description: __("Leave empty to show all CP warehouses"),
                get_data: (txt) => frappe.db.get_link_options("Warehouse", txt, { custom_cp_warehouse: 1 }),
                onchange: () => load_cp_tanker_inwards && load_cp_tanker_inwards()
            },
            { fieldtype: "Section Break" },
            {
                fieldname: "cp_inwards",
                fieldtype: "Table",
                label: __("CP Tanker Inwards sent to {0}", [frm.doc.dcs]),
                allow_bulk_edit: false,
                cannot_add_rows: true,
                cannot_delete_rows: true,
                in_place_edit: true,
                data: [],
                fields: [
                    { fieldname: "tanker_id", fieldtype: "Link", options: "Tanker Inward", label: __("Tanker ID"), read_only: 1, in_list_view: 1, columns: 2 },
                    { fieldname: "dcs", fieldtype: "Link", options: "Warehouse", label: __("CP"), read_only: 1, in_list_view: 1, columns: 2 },
                    { fieldname: "from_date", fieldtype: "Date", label: __("Date"), read_only: 1, in_list_view: 1, columns: 1 },
                    { fieldname: "qty_in_kg", fieldtype: "Float", label: __("Qty in KG"), read_only: 1, in_list_view: 1, columns: 1 },
                    { fieldname: "fat", fieldtype: "Float", label: __("FAT"), read_only: 1, in_list_view: 1, columns: 1 },
                    { fieldname: "snf", fieldtype: "Float", label: __("SNF"), read_only: 1, in_list_view: 1, columns: 1 },
                    { fieldname: "kg_fat", fieldtype: "Float", label: __("KG FAT"), read_only: 1, in_list_view: 1, columns: 1 },
                    { fieldname: "kg_snf", fieldtype: "Float", label: __("KG SNF"), read_only: 1, in_list_view: 1, columns: 1 },
                    { fieldname: "amount", fieldtype: "Currency", label: __("Amount"), read_only: 1 },
                    { fieldname: "to_date", fieldtype: "Date", label: __("To Date"), read_only: 1 }
                ]
            }
        ],
        primary_action_label: __("Add Selected"),
        primary_action() {
            const selected = dialog.fields_dict.cp_inwards.grid.get_selected_children();
            if (!selected.length) {
                frappe.msgprint(__("Please select at least one CP Tanker Inward."));
                return;
            }

            selected.forEach(row => {
                frm.add_child("milk_received_from_cp_tanker", {
                    tanker_id: row.tanker_id,
                    dcs: row.dcs,
                    qty_in_kg: row.qty_in_kg,
                    qty_in_litre: kg_to_litre(row.qty_in_kg),
                    fat: row.fat,
                    snf: row.snf,
                    kg_fat: row.kg_fat,
                    kg_snf: row.kg_snf,
                    amount: row.amount
                });
            });

            frm.refresh_field("milk_received_from_cp_tanker");
            calculate_cp_tanker_totals(frm);
            dialog.hide();
        }
    });

    load_cp_tanker_inwards = frappe.utils.debounce(() => {
        const values = dialog.get_values(true);
        const grid = dialog.fields_dict.cp_inwards.grid;
        if (!values.from_date || !values.to_date) {
            grid.df.data = [];
            grid.refresh();
            return;
        }

        frappe.call({
            method: "dairy.milk_entry.doctype.tanker_inward.tanker_inward.get_cp_tanker_inwards",
            args: {
                from_date: values.from_date,
                to_date: values.to_date,
                bmc_warehouse: frm.doc.dcs,
                milk_type: frm.doc.milk_type,
                current_name: frm.is_new() ? null : frm.doc.name,
                cp_warehouses: values.cp_warehouses || []
            },
            callback(r) {
                const already_added = new Set(
                    (frm.doc.milk_received_from_cp_tanker || []).map(row => row.tanker_id)
                );
                grid.df.data = (r.message || []).filter(row => !already_added.has(row.tanker_id));
                grid.refresh();
            }
        });
    }, 300);

    dialog.show();
    load_cp_tanker_inwards();
}

function calculate_cp_tanker_totals(frm) {
    let total_kg = 0;
    let total_kg_fat = 0;
    let total_kg_snf = 0;

    (frm.doc.milk_received_from_cp_tanker || []).forEach(row => {
        total_kg += flt(row.qty_in_kg);
        total_kg_fat += flt(row.kg_fat);
        total_kg_snf += flt(row.kg_snf);
    });

    frm.set_value("total_qty_in_litre1", kg_to_litre(total_kg));
    frm.set_value("total_qty_in_kg1", total_kg);
    frm.set_value("kg_fat1", total_kg_fat);
    frm.set_value("kg_snf1", total_kg_snf);
    frm.set_value("fat1", total_kg > 0 ? (total_kg_fat / total_kg) * 100 : 0);
    frm.set_value("snf1", total_kg > 0 ? (total_kg_snf / total_kg) * 100 : 0);

    calculate_final_totals(frm);
}


function calculate_kg_fat(frm) {
  let qty_in_kg = flt(frm.doc.si_qty_in_kg);
  let kg_fat = (qty_in_kg * flt(frm.doc.si_fat)) / 100;
  let kg_snf = (qty_in_kg * flt(frm.doc.si_snf)) / 100;
  frm.set_value("si_qty_in_liter", kg_to_litre(qty_in_kg));
  frm.set_value("si_kg_fat", kg_fat);
  frm.set_value("si_kg_snf", kg_snf);
}

function calculate_kg_snf(frm) {
  let qty_in_kg = flt(frm.doc.sr_qty_in_kg);
  let kg_fat = (qty_in_kg * flt(frm.doc.sr_fat)) / 100;
  let kg_snf = (qty_in_kg * flt(frm.doc.sr_snf)) / 100;
  frm.set_value("sr_qty_in_liter", kg_to_litre(qty_in_kg));
  frm.set_value("sr_kg_fat", kg_fat);
  frm.set_value("sr_kg_snf", kg_snf);
}

function calculate_final_totals(frm) {

    // DCS part from the rows, so repeated calls never add CP milk twice
    let dcs_kg = 0;
    let dcs_kg_fat = 0;
    let dcs_kg_snf = 0;
    (frm.doc.milk_received_from_dcs || []).forEach(row => {
        dcs_kg += flt(row.qty_in_kg);
        dcs_kg_fat += flt(row.kg_fat);
        dcs_kg_snf += flt(row.kg_snf);
    });

    let other_kg = frm.doc.total_qty_in_kg1 || 0;
    let other_kg_fat = frm.doc.kg_fat1 || 0;
    let other_kg_snf = frm.doc.kg_snf1 || 0;

    let final_kg = dcs_kg + other_kg;
    let final_kg_fat = dcs_kg_fat + other_kg_fat;
    let final_kg_snf = dcs_kg_snf + other_kg_snf;

    let final_fat = final_kg > 0 ? (final_kg_fat / final_kg) * 100 : 0;
    let final_snf = final_kg > 0 ? (final_kg_snf / final_kg) * 100 : 0;

    frm.set_value("total_qty_in_liter", kg_to_litre(final_kg));
    frm.set_value("total_qty_in_kg", final_kg);
    frm.set_value("kg_fat", final_kg_fat);
    frm.set_value("kg_snf", final_kg_snf);
    frm.set_value("fat", final_fat);
    frm.set_value("snf", final_snf);
}


// Stage-wise milk value table. Amounts are worked out on the server when the document is saved.
function render_amount_summary(frm) {
    const field = frm.get_field('amount_summary');
    if (!field) return;
    const doc = frm.doc;
    if (doc.inward_type === 'Bulk Inward') {
        field.$wrapper.html('');
        return;
    }

    const sum = (rows, key) => (rows || []).reduce((total, row) => total + flt(row[key]), 0);
    const stage = (label, kg, kg_fat, kg_snf, amount, extra = {}) => ({ label, kg: flt(kg), kg_fat: flt(kg_fat), kg_snf: flt(kg_snf), amount: flt(amount), ...extra });

    const collected = stage(__('Collected from DCS (paid to farmers)'),
        sum(doc.milk_received_from_dcs, 'qty_in_kg'), sum(doc.milk_received_from_dcs, 'kg_fat'),
        sum(doc.milk_received_from_dcs, 'kg_snf'), doc.collected_amount);
    const cp = stage(__('CP Tankers'), doc.total_qty_in_kg1, doc.kg_fat1, doc.kg_snf1, doc.cp_amount);
    const sale = stage(__('Depot Sale (less)'), doc.si_qty_in_kg, doc.si_kg_fat, doc.si_kg_snf, doc.depot_sale_amount);
    const ret = stage(__('Depot Sales Return (add)'), doc.sr_qty_in_kg, doc.sr_kg_fat, doc.sr_kg_snf, doc.depot_return_amount);
    const expected = stage(__('Expected'),
        collected.kg + cp.kg - sale.kg + ret.kg, collected.kg_fat + cp.kg_fat - sale.kg_fat + ret.kg_fat,
        collected.kg_snf + cp.kg_snf - sale.kg_snf + ret.kg_snf, doc.expected_amount, { bold: true });
    const received = stage(__('Received in Tanker'),
        sum(doc.milk_received_from_tanker, 'qty_in_kg'), sum(doc.milk_received_from_tanker, 'kg_fat'),
        sum(doc.milk_received_from_tanker, 'kg_snf'), doc.received_amount, { bold: true });
    const diff = stage(__('Difference (Received - Expected)'),
        sum(doc.difference_of_dcs_and_tanker_milk_received, 'qty_in_kg'),
        sum(doc.difference_of_dcs_and_tanker_milk_received, 'kg_fat'),
        sum(doc.difference_of_dcs_and_tanker_milk_received, 'kg_snf'), doc.difference_amount, { bold: true, signed: true });

    const rows = [collected];
    if (cp.kg) rows.push(cp);
    if (sale.kg) rows.push(sale);
    if (ret.kg) rows.push(ret);
    rows.push(expected, received, diff);

    const leg = doc.cp_collection ? __('CP to BMC') : __('BMC to Plant');
    const losses = [];
    if (cp.kg) {
        losses.push([__('CP to BMC'), doc.cp_diff_kg, doc.cp_diff_kg_fat, doc.cp_diff_kg_snf, doc.cp_diff_amount]);
        losses.push([leg, diff.kg, diff.kg_fat, diff.kg_snf, diff.amount]);
        losses.push([__('Total'), flt(doc.cp_diff_kg) + diff.kg, flt(doc.cp_diff_kg_fat) + diff.kg_fat,
            flt(doc.cp_diff_kg_snf) + diff.kg_snf, flt(doc.cp_diff_amount) + diff.amount]);
    }

    const num = (value, precision) => format_number(value, null, precision);
    const money = (value) => format_currency(value, frappe.defaults.get_default('currency'), 2);
    const colour = (value, signed) => (signed && value < 0 ? 'color: var(--red-600);' : signed && value > 0 ? 'color: var(--green-600);' : '');

    const body = rows.map(r => {
        const litre = kg_to_litre(r.kg);
        const fat = r.kg ? (r.kg_fat / r.kg) * 100 : 0;
        const snf = r.kg ? (r.kg_snf / r.kg) * 100 : 0;
        const per_kg = r.kg ? r.amount / r.kg : 0;
        const per_litre = litre ? r.amount / litre : 0;
        const style = (r.bold ? 'font-weight: 600;' : '');
        const c = (value) => colour(value, r.signed);
        return `<tr style="${style}">
            <td>${r.label}</td>
            <td class="text-right" style="${c(r.kg)}">${num(r.kg, 2)}</td>
            <td class="text-right" style="${c(r.kg)}">${num(litre, 2)}</td>
            <td class="text-right" style="${c(r.kg_fat)}">${r.signed ? num(flt(doc.difference_of_dcs_and_tanker_milk_received?.[0]?.fat), 2) : num(fat, 2)}</td>
            <td class="text-right" style="${c(r.kg_snf)}">${r.signed ? num(flt(doc.difference_of_dcs_and_tanker_milk_received?.[0]?.snf), 2) : num(snf, 2)}</td>
            <td class="text-right" style="${c(r.kg_fat)}">${num(r.kg_fat, 3)}</td>
            <td class="text-right" style="${c(r.kg_snf)}">${num(r.kg_snf, 3)}</td>
            <td class="text-right" style="${c(r.amount)}">${money(r.amount)}</td>
            <td class="text-right">${r.signed ? '' : money(per_kg)}</td>
            <td class="text-right">${r.signed ? '' : money(per_litre)}</td>
        </tr>`;
    }).join('');

    const loss_body = losses.map(([label, kg, kg_fat, kg_snf, amount], i) => `
        <tr style="${i === losses.length - 1 ? 'font-weight: 600;' : ''}">
            <td>${label}</td>
            <td class="text-right" style="${colour(flt(kg), true)}">${num(flt(kg), 2)}</td>
            <td class="text-right" style="${colour(flt(kg_fat), true)}">${num(flt(kg_fat), 3)}</td>
            <td class="text-right" style="${colour(flt(kg_snf), true)}">${num(flt(kg_snf), 3)}</td>
            <td class="text-right" style="${colour(flt(amount), true)}">${money(flt(amount))}</td>
        </tr>`).join('');
    const loss_table = losses.length ? `
        <table class="table table-bordered table-sm" style="margin: 10px 0 6px;">
            <thead><tr>
                <th>${__('Gain / Loss')}</th>
                <th class="text-right">${__('KG')}</th>
                <th class="text-right">${__('KG FAT')}</th>
                <th class="text-right">${__('KG SNF')}</th>
                <th class="text-right">${__('Amount')}</th>
            </tr></thead>
            <tbody>${loss_body}</tbody>
        </table>` : '';

    const no_rate = doc.rate_source === 'No rate';
    const rate_line = no_rate
        ? `<span style="color: var(--red-600);">${__('No FAT/SNF rate found for this DCS. Set a Milk Rate or the default rates in Farmer Incentive Settings.')}</span>`
        : __('FAT {0} per KG FAT, SNF {1} per KG SNF ({2})', [money(doc.fat_rate), money(doc.snf_rate), doc.rate_source || '-']);
    const tolerance_line = doc.loss_above_tolerance
        ? `<span class="indicator-pill red">${__('Loss above tolerance ({0}% of KG FAT)', [num(doc.loss_tolerance, 2)])}</span>`
        : (doc.rate_source ? `<span class="indicator-pill green">${__('Within tolerance ({0}% of KG FAT)', [num(doc.loss_tolerance, 2)])}</span>` : '');
    const stale = frm.is_dirty() || frm.is_new()
        ? `<div class="text-muted small">${__('Amounts are worked out when you save.')}</div>` : '';

    field.$wrapper.html(`
        <div style="overflow-x: auto;">
        <table class="table table-bordered table-sm" style="margin-bottom: 6px;">
            <thead><tr>
                <th>${__('Stage')}</th>
                <th class="text-right">${__('KG')}</th>
                <th class="text-right">${__('Litre')}</th>
                <th class="text-right">${__('FAT %')}</th>
                <th class="text-right">${__('SNF %')}</th>
                <th class="text-right">${__('KG FAT')}</th>
                <th class="text-right">${__('KG SNF')}</th>
                <th class="text-right">${__('Amount')}</th>
                <th class="text-right">${__('Per KG')}</th>
                <th class="text-right">${__('Per Litre')}</th>
            </tr></thead>
            <tbody>${body}</tbody>
        </table>
        ${loss_table}
        </div>
        <div class="small">${rate_line}</div>
        <div style="margin-top: 6px;">${tolerance_line}</div>
        ${stale}
    `);
}
