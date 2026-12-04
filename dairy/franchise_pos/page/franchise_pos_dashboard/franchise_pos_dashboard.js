frappe.pages["franchise-pos-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Franchise POS Dashboard"), single_column: true });
	new FranchisePOSDashboard(page);
};

const FP_BDF = "#3b5bdb"; // BDF items
const FP_OWN = "#0ca678"; // the shop's own items
const FP_MODES = ["#3b5bdb", "#0ca678", "#f59f00", "#ae3ec9", "#1098ad", "#e8590c", "#868e96"];

class FranchisePOSDashboard {
	constructor(page) {
		this.page = page;
		this.body = $('<div class="fp"></div>').appendTo(page.main);
		this.add_style();
		const today = frappe.datetime.get_today();
		this.from = page.add_field({ fieldname: "from_date", label: __("From"), fieldtype: "Date",
			default: frappe.datetime.add_days(today, -6), change: () => this.load() });
		this.to = page.add_field({ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: today,
			change: () => this.load() });
		this.franchise = page.add_field({ fieldname: "franchise", label: __("Franchise"), fieldtype: "Link",
			options: "Customer", get_query: () => ({ filters: { custom_franchise_pos: 1 } }), change: () => this.load() });
		page.set_secondary_action(__("Refresh"), () => this.load(true), "refresh");
		this.body.html(`<div class="fp-loading">${__("Loading")}…</div>`);
		this.load();
	}

	// quick ranges: set both dates, then load once
	async set_range(key) {
		const t = frappe.datetime.get_today();
		const ranges = {
			today: [t, t],
			yesterday: [frappe.datetime.add_days(t, -1), frappe.datetime.add_days(t, -1)],
			week: [frappe.datetime.add_days(t, -6), t],
			month: [frappe.datetime.month_start(), t],
			days30: [frappe.datetime.add_days(t, -29), t],
		};
		this.silent = true;
		await this.from.set_value(ranges[key][0]);
		await this.to.set_value(ranges[key][1]);
		this.silent = false;
		this.load();
	}

	load(force) {
		if (this.silent) return;
		const args = { from_date: this.from.get_value(), to_date: this.to.get_value(), franchise: this.franchise.get_value() || null };
		if (!args.from_date || !args.to_date) return;
		const key = JSON.stringify(args);
		if (key === this.loading && !force) return;
		this.loading = key;
		this.body.addClass("fp-busy");
		frappe.call({ method: "dairy.franchise_pos.page.franchise_pos_dashboard.franchise_pos_dashboard.get_data", args })
			.then((r) => { if (this.loading === key) this.render(r.message); })
			.always(() => { if (this.loading === key) { this.loading = null; this.body.removeClass("fp-busy"); } });
	}

	render(d) {
		const cur = frappe.defaults.get_default("currency");
		const money = (v) => format_currency(v || 0, cur, 0);
		const short = (v) => {
			// ₹1.2L / ₹12.5K for the big numbers, full value in the tooltip
			const a = Math.abs(v || 0), s = v < 0 ? "-" : "";
			if (a >= 1e7) return `${s}₹${(a / 1e7).toFixed(2)}Cr`;
			if (a >= 1e5) return `${s}₹${(a / 1e5).toFixed(2)}L`;
			if (a >= 1e4) return `${s}₹${(a / 1e3).toFixed(1)}K`;
			return money(v);
		};
		const esc = frappe.utils.escape_html;
		const date = (v) => (v ? frappe.datetime.str_to_user(v) : "–");
		const sdate = (v) => {
			// short date for the table: 04 Dec (year only when not this year)
			if (!v) return "<span class='fp-muted'>–</span>";
			const m = moment(v);
			return m.format(m.year() === moment().year() ? "DD MMM" : "DD MMM YY");
		};
		const pct = (a, b) => (b ? (a / b) * 100 : 0);
		const k = d.kpi;
		const bdf = k.net_sales - k.own_sales;
		const gross = k.net_sales + k.discount;
		const avg = k.bills ? k.net_sales / k.bills : 0;
		const prev_avg = k.prev_bills ? k.prev_sales / k.prev_bills : 0;
		const delta = (now, before) => {
			if (!before) return now ? `<span class="fp-delta flat">${__("new")}</span>` : "";
			const c = ((now - before) / Math.abs(before)) * 100;
			const cls = Math.abs(c) < 0.5 ? "flat" : c > 0 ? "up" : "down";
			const arrow = cls === "up" ? "▲" : cls === "down" ? "▼" : "•";
			return `<span class="fp-delta ${cls}">${arrow} ${Math.abs(c).toFixed(1)}%</span>`;
		};
		const period = d.from_date === d.to_date
			? frappe.datetime.str_to_user(d.from_date)
			: `${frappe.datetime.str_to_user(d.from_date)} – ${frappe.datetime.str_to_user(d.to_date)}`;
		const vs = __("vs previous {0} days", [k.days]);

		// ---------------------------------------------------------------- headline cards
		const bdf_share = pct(bdf, k.net_sales), own_share = pct(k.own_sales, k.net_sales);
		const share = (v) => (v > 0 && v < 1 ? "<1" : v > 99 && v < 100 ? ">99" : v.toFixed(0)) + "%";
		const hero = `
			<div class="fp-hero">
				<div class="fp-kpi fp-kpi-main">
					<div class="fp-kpi-label">${__("Net Sales")}</div>
					<div class="fp-kpi-value" title="${money(k.net_sales)}">${short(k.net_sales)}</div>
					<div class="fp-kpi-foot">${delta(k.net_sales, k.prev_sales)}<span>${vs} · ${short(k.prev_sales)}</span></div>
				</div>
				<div class="fp-kpi">
					<div class="fp-kpi-label">${__("Bills")}</div>
					<div class="fp-kpi-value">${format_number(k.bills, null, 0)}</div>
					<div class="fp-kpi-foot">${delta(k.bills, k.prev_bills)}<span>${__("avg bill")} ${money(avg)} ${delta(avg, prev_avg)}</span></div>
				</div>
				<div class="fp-kpi">
					<div class="fp-kpi-label">${__("BDF vs Own Items")}</div>
					<div class="fp-kpi-value" title="${money(bdf)}">${short(bdf)}<small> ${__("BDF")}</small></div>
					<div class="fp-split"><i style="width:${bdf_share}%;background:${FP_BDF}"></i><i style="width:${own_share}%;background:${FP_OWN}"></i></div>
					<div class="fp-kpi-foot fp-legend">
						<span><b style="background:${FP_BDF}"></b>${__("BDF")} ${share(bdf_share)}</span>
						<span><b style="background:${FP_OWN}"></b>${__("Own")} ${short(k.own_sales)} · ${share(own_share)}</span>
					</div>
				</div>
				<div class="fp-kpi">
					<div class="fp-kpi-label">${__("Discount Given")}</div>
					<div class="fp-kpi-value ${k.discount ? "fp-warn" : ""}" title="${money(k.discount)}">${short(k.discount)}</div>
					<div class="fp-kpi-foot"><span>${pct(k.discount, gross).toFixed(1)}% ${__("of bill value")} · ${short(gross)}</span></div>
				</div>
			</div>`;

		// ---------------------------------------------------------------- status strip
		const tone = (bad) => (bad ? "bad" : "good");
		const tiles = [
			{ label: __("Billed Today"), value: `${k.billed_today}<small> / ${k.franchises}</small>`,
				bar: pct(k.billed_today, k.franchises), note: __("franchises") },
			{ label: __("Day Close Pending"), value: k.close_pending, tone: tone(k.close_pending), note: __("franchises") },
			d.can_cash ? { label: __("Cash Short"), value: money(-k.cash_short), tone: tone(k.cash_short), note: __("at day close") } : null,
			d.can_delivery ? { label: __("Deliveries Waiting"), value: k.deliveries_waiting, tone: tone(k.deliveries_waiting || k.delivery_loss),
				note: k.delivery_loss ? __("{0} not settled", [money(k.delivery_loss)]) : __("all settled") } : null,
			d.can_invoice ? { label: __("Bought from BDF"), value: short(k.bought), note: __("invoice value") } : null,
			d.can_stock ? { label: __("Stock in Hand"), value: short(k.stock_value), note: __("at MRP, now") } : null,
			d.can_stock ? { label: __("Wastage"), value: short(k.wastage_value), tone: k.wastage_value ? "warn" : null, note: __("at MRP") } : null,
		].filter(Boolean);
		const strip = `<div class="fp-strip">${tiles.map((t) => `
			<div class="fp-tile ${t.tone ? "fp-" + t.tone : ""}">
				<div class="fp-tile-label"><span class="fp-dot"></span>${t.label}</div>
				<div class="fp-tile-value">${t.value}</div>
				${t.bar !== undefined ? `<div class="fp-meter"><i style="width:${t.bar}%"></i></div>` : ""}
				<div class="fp-tile-note">${t.note}</div>
			</div>`).join("")}</div>`;

		// ---------------------------------------------------------------- payment mode (donut)
		const mode_total = d.modes.reduce((s, m) => s + Math.max(m.amount, 0), 0);
		let at = 0;
		const stops = d.modes.filter((m) => m.amount > 0).map((m, i) => {
			const a = at, b = (at += pct(m.amount, mode_total));
			return `${FP_MODES[i % FP_MODES.length]} ${a}% ${b}%`;
		});
		const modes = `
			<div class="fp-card">
				<div class="fp-card-head"><div class="fp-card-title">${__("Payment Mode")}</div></div>
				${mode_total ? `
				<div class="fp-donut-wrap">
					<div class="fp-donut" style="background:conic-gradient(${stops.join(",")})">
						<div><b>${short(mode_total)}</b><span>${__("collected")}</span></div></div>
					<div class="fp-modes">${d.modes.filter((m) => m.amount > 0).map((m, i) => `
						<div class="fp-mode"><b style="background:${FP_MODES[i % FP_MODES.length]}"></b>
							<span class="fp-mode-name">${esc(m.payment_mode || "-")}</span>
							<span class="fp-mode-amt">${money(m.amount)}</span>
							<span class="fp-mode-pct">${pct(m.amount, mode_total).toFixed(0)}%</span></div>`).join("")}
					</div>
				</div>` : `<div class="fp-empty">${__("No bills in this period")}</div>`}
			</div>`;

		// ---------------------------------------------------------------- franchise table
		const top_sale = Math.max(...d.franchises.map((r) => r.net_sales), 1);
		const initials = (s) => esc((s || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase());
		const rows = d.franchises.map((r) => `
			<tr data-search="${esc(`${r.franchise} ${r.franchise_name || ""} ${r.territory || ""}`.toLowerCase())}">
				<td><div class="fp-shop">
					<div class="fp-avatar">${initials(r.franchise_name || r.franchise)}</div>
					<div><a href="/app/customer/${encodeURIComponent(r.franchise)}">${esc(r.franchise_name || r.franchise)}</a>
					<div class="fp-sub">${esc([r.franchise, r.territory].filter(Boolean).join(" · "))}</div></div></div></td>
				<td class="fp-num"><div class="fp-strong">${money(r.net_sales)}</div>
					<div class="fp-rowbar"><i style="width:${pct(r.bdf_sales, top_sale)}%;background:${FP_BDF}"></i><i style="width:${pct(r.own_sales, top_sale)}%;background:${FP_OWN}"></i></div>
					${r.own_sales ? `<div class="fp-sub">${__("BDF")} ${short(r.bdf_sales)} · ${__("Own")} ${short(r.own_sales)}</div>` : ""}</td>
				<td class="fp-num">${r.bills || "<span class='fp-muted'>–</span>"}</td>
				<td class="fp-num">${r.discount ? `<span class="fp-amber">${money(r.discount)}</span>` : "<span class='fp-muted'>–</span>"}</td>
				${d.can_invoice ? `<td class="fp-num">${r.bought ? money(r.bought) : "<span class='fp-muted'>–</span>"}</td>` : ""}
				${d.can_stock ? `<td class="fp-num">${money(r.stock_value)}</td>
					<td class="fp-num">${r.wastage_value ? `<span class="fp-amber">${money(r.wastage_value)}</span>` : "<span class='fp-muted'>–</span>"}</td>` : ""}
				${d.can_cash ? `<td class="fp-num">${r.cash_difference
					? `<span class="${r.cash_difference < 0 ? "fp-red" : "fp-green"}">${money(r.cash_difference)}</span>` : "<span class='fp-muted'>–</span>"}</td>` : ""}
				${d.can_delivery ? `<td>${r.deliveries_waiting ? `<span class="fp-chip amber">${__("{0} waiting", [r.deliveries_waiting])}</span>` : ""}
					${r.delivery_loss ? `<div class="fp-sub fp-red">${__("Not settled")} ${money(r.delivery_loss)}</div>` : ""}
					${r.deliveries_auto ? `<div class="fp-sub">${__("{0} auto", [r.deliveries_auto])}</div>` : ""}
					${!r.deliveries_waiting && !r.delivery_loss && !r.deliveries_auto ? "<span class='fp-muted'>–</span>" : ""}</td>` : ""}
				<td class="fp-nowrap">${sdate(r.last_bill)}</td>
				<td>${r.close_pending
					? `<span class="fp-chip red">${__("Pending since {0}", [sdate(r.pending_close)])}</span>`
					: r.last_close
						? `<span class="fp-chip ${r.last_close_auto ? "amber" : "green"}">${sdate(r.last_close)}${r.last_close_auto ? " · " + __("auto") : ""}</span>`
						: "<span class='fp-muted'>–</span>"}</td>
			</tr>`).join("");
		const cols = 6 + (d.can_invoice ? 1 : 0) + (d.can_stock ? 2 : 0) + (d.can_cash ? 1 : 0) + (d.can_delivery ? 1 : 0);
		const table = `
			<div class="fp-card">
				<div class="fp-card-head">
					<div class="fp-card-title">${__("Franchise-wise")}<span class="fp-count">${d.franchises.length}</span></div>
					<input class="fp-search" type="search" placeholder="${__("Search franchise")}">
				</div>
				<div class="fp-scroll"><table class="fp-table"><thead><tr>
					<th>${__("Franchise")}</th><th class="fp-num">${__("Sales (net)")}</th>
					<th class="fp-num">${__("Bills")}</th><th class="fp-num">${__("Discount")}</th>
					${d.can_invoice ? `<th class="fp-num">${__("Bought from BDF")}</th>` : ""}
					${d.can_stock ? `<th class="fp-num">${__("Stock in Hand")}</th><th class="fp-num">${__("Wastage")}</th>` : ""}
					${d.can_cash ? `<th class="fp-num">${__("Cash +/-")}</th>` : ""}
					${d.can_delivery ? `<th>${__("Deliveries")}</th>` : ""}
					<th>${__("Last Bill")}</th><th>${__("Day Close")}</th>
				</tr></thead><tbody>${rows || `<tr><td colspan="${cols}" class="fp-empty">${__("No franchises")}</td></tr>`}</tbody></table></div>
			</div>`;

		// ---------------------------------------------------------------- top items
		const top_item = Math.max(...d.items.map((i) => i.amount), 1);
		const items = d.items.map((i, n) => `
			<div class="fp-item">
				<div class="fp-rank">${n + 1}</div>
				<div class="fp-item-main">
					<div class="fp-item-row"><span class="fp-item-name">${esc(i.item_name || i.item_code)}</span>
						${i.item_doctype === "Franchise Item" ? `<span class="fp-chip teal">${__("Own")}</span>` : ""}
						<span class="fp-item-amt">${money(i.amount)}</span></div>
					<div class="fp-item-bar"><i style="width:${pct(i.amount, top_item)}%;background:${i.item_doctype === "Franchise Item" ? FP_OWN : FP_BDF}"></i></div>
					<div class="fp-sub">${format_number(i.qty, null, i.qty % 1 ? 2 : 0)} ${esc(i.uom || "")} ${__("sold")}</div>
				</div>
			</div>`).join("");

		this.body.html(`
			<div class="fp-head">
				<div>
					<div class="fp-eyebrow">${__("Franchise POS")}</div>
					<div class="fp-title">${__("Sales Overview")}</div>
					<div class="fp-period">${period} · ${k.days} ${k.days === 1 ? __("day") : __("days")} ·
						${this.franchise.get_value() ? esc(this.franchise.get_value()) : __("all {0} franchises", [k.franchises])}</div>
				</div>
				<div class="fp-ranges">${[["today", __("Today")], ["yesterday", __("Yesterday")], ["week", __("7 days")],
					["month", __("This month")], ["days30", __("30 days")]].map(([key, label]) =>
					`<button class="fp-range" data-range="${key}">${label}</button>`).join("")}</div>
			</div>
			${hero}
			${strip}
			<div class="fp-grid">
				<div class="fp-card">
					<div class="fp-card-head"><div class="fp-card-title">${__("Daily Sales")}</div>
						<div class="fp-sub">${__("net of returns and discount")}</div></div>
					<div class="fp-chart"></div>
				</div>
				${modes}
			</div>
			${table}
			<div class="fp-card">
				<div class="fp-card-head"><div class="fp-card-title">${__("Top Items")}</div><div class="fp-sub">${__("by net sales")}</div></div>
				${items ? `<div class="fp-items">${items}</div>` : `<div class="fp-empty">${__("Nothing sold in this period")}</div>`}
			</div>`);

		this.body.find(".fp-range").on("click", (e) => this.set_range($(e.currentTarget).data("range")));
		this.body.find(".fp-search").on("input", (e) => {
			const q = (e.target.value || "").toLowerCase().trim();
			this.body.find(".fp-table tbody tr[data-search]").each((_, tr) => $(tr).toggle(!q || tr.dataset.search.includes(q)));
		});

		const chart_el = this.body.find(".fp-chart")[0];
		if (d.trend.length) {
			const by_day = Object.fromEntries(d.trend.map((t) => [t.posting_date, t]));
			const days = [];
			for (let x = d.from_date; x <= d.to_date && days.length < 92; x = frappe.datetime.add_days(x, 1)) {
				days.push(by_day[x] || { posting_date: x, bdf: 0, own: 0 });
			}
			new frappe.Chart(chart_el, {
				type: "bar", height: 260, colors: [FP_BDF, FP_OWN],
				data: {
					labels: days.map((t) => frappe.datetime.str_to_user(t.posting_date).slice(0, 5)),
					datasets: [
						{ name: __("BDF items"), values: days.map((t) => t.bdf) },
						{ name: __("Own items"), values: days.map((t) => t.own) },
					],
				},
				barOptions: { stacked: 1, spaceRatio: days.length > 20 ? 0.3 : 0.55 },
				axisOptions: { xIsSeries: true, shortenYAxisNumbers: 1 },
				tooltipOptions: { formatTooltipY: (v) => money(v) },
			});
		} else {
			$(chart_el).html(`<div class="fp-empty">${__("No bills in this period")}</div>`);
		}
	}

	add_style() {
		if (document.getElementById("fp-dash-style")) return;
		$(`<style id="fp-dash-style">
			.fp { padding: 8px 0 40px; transition: opacity .2s; font-variant-numeric: tabular-nums; }
			.fp.fp-busy { opacity: .55; pointer-events: none; }
			.fp-loading, .fp-empty { color: var(--text-muted); text-align: center; padding: 48px 0; }
			.fp-card, .fp-kpi, .fp-tile { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 14px;
				box-shadow: 0 1px 2px rgba(16,24,40,.04), 0 1px 3px rgba(16,24,40,.03); }
			.fp-card { padding: 18px 20px; margin-bottom: 16px; }
			.fp-sub { font-size: 11.5px; color: var(--text-muted); margin-top: 2px; }
			.fp-muted { color: var(--text-light, var(--text-muted)); }
			.fp-red { color: #e03131; } .fp-green { color: #2b8a3e; } .fp-amber { color: #e67700; }

			/* header */
			.fp-head { display: flex; justify-content: space-between; align-items: flex-end; flex-wrap: wrap; gap: 14px; margin: 6px 0 18px; }
			.fp-eyebrow { font-size: 11px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: ${FP_BDF}; }
			.fp-title { font-size: 24px; font-weight: 700; letter-spacing: -.02em; color: var(--heading-color, var(--text-color)); line-height: 1.25; }
			.fp-period { font-size: 13px; color: var(--text-muted); margin-top: 2px; }
			.fp-ranges { display: inline-flex; background: var(--subtle-fg, var(--control-bg)); border-radius: 10px; padding: 3px; gap: 2px; }
			.fp-range { border: 0; background: transparent; padding: 6px 12px; border-radius: 8px; font-size: 12.5px; color: var(--text-muted); font-weight: 500; }
			.fp-range:hover { background: var(--card-bg); color: var(--text-color); box-shadow: 0 1px 2px rgba(0,0,0,.06); }

			/* headline cards */
			.fp-hero { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin-bottom: 14px; }
			.fp-kpi { padding: 18px 20px; position: relative; overflow: hidden; }
			.fp-kpi-main { background: linear-gradient(135deg, #3b5bdb 0%, #1c3faa 100%); border-color: transparent; color: #fff; }
			.fp-kpi-main::after { content: ""; position: absolute; right: -40px; top: -40px; width: 140px; height: 140px; border-radius: 50%;
				background: rgba(255,255,255,.08); }
			.fp-kpi-label { font-size: 12.5px; font-weight: 500; color: var(--text-muted); }
			.fp-kpi-main .fp-kpi-label, .fp-kpi-main .fp-kpi-foot span { color: rgba(255,255,255,.8); }
			.fp-kpi-value { font-size: 30px; font-weight: 700; letter-spacing: -.02em; margin: 6px 0 8px; line-height: 1.1;
				color: var(--heading-color, var(--text-color)); }
			.fp-kpi-main .fp-kpi-value { color: #fff; }
			.fp-kpi-value small { font-size: 13px; font-weight: 500; color: var(--text-muted); letter-spacing: 0; }
			.fp-kpi-value.fp-warn { color: #e67700; }
			.fp-kpi-foot { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; font-size: 12px; color: var(--text-muted); }
			.fp-delta { font-size: 11.5px; font-weight: 600; padding: 2px 7px; border-radius: 20px; white-space: nowrap; }
			.fp-delta.up { background: rgba(55,178,77,.14); color: #2b8a3e; } .fp-delta.down { background: rgba(240,62,62,.12); color: #e03131; }
			.fp-delta.flat { background: var(--subtle-fg, #f1f3f5); color: var(--text-muted); }
			.fp-kpi-main .fp-delta { background: rgba(255,255,255,.18); color: #fff; }
			.fp-split { display: flex; height: 8px; border-radius: 6px; overflow: hidden; background: var(--subtle-fg, #f1f3f5); margin-bottom: 8px; }
			.fp-split i { display: block; height: 100%; }
			.fp-legend { display: flex; gap: 14px; flex-wrap: wrap; font-size: 12px; color: var(--text-muted); }
			.fp-legend b { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 6px; }

			/* status strip */
			.fp-strip { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 16px; }
			.fp-tile { padding: 12px 14px; }
			.fp-tile-label { font-size: 11.5px; color: var(--text-muted); display: flex; align-items: center; gap: 6px; }
			.fp-dot { width: 7px; height: 7px; border-radius: 50%; background: #adb5bd; }
			.fp-good .fp-dot { background: #37b24d; } .fp-bad .fp-dot { background: #f03e3e; } .fp-warn .fp-dot { background: #f59f00; }
			.fp-bad { border-color: rgba(240,62,62,.35); }
			.fp-tile-value { font-size: 19px; font-weight: 650; margin: 4px 0 2px; color: var(--heading-color, var(--text-color)); }
			.fp-tile-value small { font-size: 12px; color: var(--text-muted); font-weight: 500; }
			.fp-bad .fp-tile-value { color: #e03131; }
			.fp-tile-note { font-size: 11px; color: var(--text-muted); }
			.fp-meter { height: 4px; border-radius: 4px; background: var(--subtle-fg, #f1f3f5); margin: 5px 0 4px; overflow: hidden; }
			.fp-meter i { display: block; height: 100%; background: ${FP_BDF}; border-radius: 4px; }

			/* cards */
			.fp-grid { display: grid; grid-template-columns: minmax(0, 2fr) minmax(280px, 1fr); gap: 16px; }
			@media (max-width: 991px) { .fp-grid { grid-template-columns: 1fr; } }
			.fp-card-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 14px; flex-wrap: wrap; }
			.fp-card-title { font-size: 15px; font-weight: 650; color: var(--heading-color, var(--text-color)); display: flex; align-items: center; gap: 8px; }
			.fp-count { font-size: 11px; font-weight: 600; background: var(--subtle-fg, #f1f3f5); color: var(--text-muted); padding: 1px 8px; border-radius: 20px; }
			.fp-search { border: 1px solid var(--border-color); background: var(--control-bg); border-radius: 8px; padding: 6px 10px; font-size: 13px; width: 220px; }
			.fp-search:focus { outline: none; border-color: ${FP_BDF}; }

			/* donut */
			.fp-donut-wrap { display: flex; flex-direction: column; align-items: center; gap: 18px; padding-top: 6px; }
			.fp-donut { width: 170px; height: 170px; border-radius: 50%; display: grid; place-items: center; }
			.fp-donut > div { width: 118px; height: 118px; border-radius: 50%; background: var(--card-bg); display: flex; flex-direction: column;
				align-items: center; justify-content: center; }
			.fp-donut b { font-size: 18px; color: var(--heading-color, var(--text-color)); } .fp-donut span { font-size: 11px; color: var(--text-muted); }
			.fp-modes { width: 100%; }
			.fp-mode { display: flex; align-items: center; gap: 8px; padding: 7px 0; border-top: 1px solid var(--border-color); font-size: 13px; }
			.fp-mode b { width: 9px; height: 9px; border-radius: 3px; flex: none; }
			.fp-mode-name { flex: 1; } .fp-mode-amt { font-weight: 600; } .fp-mode-pct { width: 40px; text-align: right; color: var(--text-muted); font-size: 12px; }

			/* table */
			.fp-scroll { overflow-x: auto; margin: 0 -20px; padding: 0 20px; }
			.fp-table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 13px; }
			.fp-table th { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .05em; color: var(--text-muted);
				padding: 9px 10px; border-bottom: 1px solid var(--border-color); white-space: nowrap; background: var(--subtle-fg, transparent); }
			.fp-table th:first-child { border-radius: 8px 0 0 0; } .fp-table th:last-child { border-radius: 0 8px 0 0; }
			.fp-table td { padding: 11px 10px; border-bottom: 1px solid var(--border-color); vertical-align: middle; }
			.fp-table tbody tr:last-child td { border-bottom: 0; }
			.fp-table tbody tr:hover td { background: var(--subtle-accent, rgba(59,91,219,.03)); }
			.fp-num { text-align: right; white-space: nowrap; } .fp-nowrap { white-space: nowrap; }
			.fp-strong { font-weight: 650; color: var(--heading-color, var(--text-color)); }
			.fp-shop { display: flex; align-items: center; gap: 10px; min-width: 190px; }
			.fp-shop a { font-weight: 600; color: var(--heading-color, var(--text-color)); }
			.fp-avatar { width: 32px; height: 32px; border-radius: 9px; flex: none; display: grid; place-items: center; font-size: 11.5px; font-weight: 700;
				color: ${FP_BDF}; background: rgba(59,91,219,.1); }
			.fp-rowbar { display: flex; justify-content: flex-end; height: 4px; width: 120px; margin: 5px 0 0 auto; border-radius: 4px;
				background: var(--subtle-fg, #f1f3f5); overflow: hidden; }
			.fp-rowbar i { display: block; height: 100%; }
			.fp-chip { display: inline-block; font-size: 11.5px; font-weight: 600; padding: 3px 9px; border-radius: 20px; white-space: nowrap; }
			.fp-chip.green { background: rgba(55,178,77,.14); color: #2b8a3e; } .fp-chip.red { background: rgba(240,62,62,.12); color: #e03131; }
			.fp-chip.amber { background: rgba(245,159,0,.15); color: #e67700; } .fp-chip.teal { background: rgba(12,166,120,.14); color: #087f5b; }

			/* top items */
			.fp-items { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); column-gap: 32px; }
			.fp-item { display: flex; gap: 12px; padding: 10px 0; border-top: 1px solid var(--border-color); }
			.fp-rank { width: 24px; height: 24px; flex: none; border-radius: 7px; display: grid; place-items: center; font-size: 11.5px; font-weight: 700;
				background: var(--subtle-fg, #f1f3f5); color: var(--text-muted); }
			.fp-item:nth-child(-n+3) .fp-rank { background: rgba(59,91,219,.12); color: ${FP_BDF}; }
			.fp-item-main { flex: 1; min-width: 0; }
			.fp-item-row { display: flex; align-items: center; gap: 8px; font-size: 13px; }
			.fp-item-name { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
			.fp-item-amt { margin-left: auto; font-weight: 650; white-space: nowrap; }
			.fp-item-bar { height: 5px; border-radius: 4px; background: var(--subtle-fg, #f1f3f5); margin: 6px 0 3px; overflow: hidden; }
			.fp-item-bar i { display: block; height: 100%; border-radius: 4px; }
		</style>`).appendTo(document.head);
	}
}
