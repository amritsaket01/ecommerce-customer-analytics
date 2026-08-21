"""
gen_dashboard.py
================
Stage 8 (live visual) — generate an interactive web dashboard that mirrors the
Power BI design. Computes all aggregates from data/processed/ and emits a single
self-contained index.html (data embedded as JSON, Chart.js vendored locally).

Run:  python src/gen_dashboard.py
Then:  python -m http.server 8000 --directory powerbi/dashboard
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.utils import PROCESSED, project_root

DASH = project_root() / "powerbi" / "dashboard"


def load():
    customers = pd.read_csv(PROCESSED / "customers.csv", parse_dates=["signup_date"])
    products = pd.read_csv(PROCESSED / "products.csv")
    orders = pd.read_csv(PROCESSED / "orders.csv", parse_dates=["order_date"])
    tx = pd.read_csv(PROCESSED / "ecommerce_transactions.csv")
    rfm = pd.read_csv(PROCESSED / "rfm_scored.csv")
    cohort = pd.read_csv(PROCESSED / "cohort_retention.csv")
    return customers, products, orders, tx, rfm, cohort


def build_data() -> dict:
    customers, products, orders, tx, rfm, cohort = load()

    rev_o = orders[orders["is_revenue"]]
    rev = tx.merge(orders[["order_id", "customer_id", "order_date", "is_revenue"]], on="order_id")
    rev = rev[rev["is_revenue"]]
    rev = rev.merge(customers[["customer_id", "country", "customer_segment"]], on="customer_id")
    rev = rev.merge(products[["product_id", "product_name", "category", "brand"]], on="product_id")

    def fmt_month(ts): return ts.dt.to_period("M").astype(str)

    # ---------------- KPI ----------------
    total_revenue = float(rev_o["order_value"].sum())
    revenue_orders = int(rev_o["order_id"].nunique())
    active = int((customers["order_count"] > 0).sum())
    repeat = int((customers["order_count"] > 1).sum())
    kpi = {
        "total_revenue": round(total_revenue, 2),
        "revenue_orders": revenue_orders,
        "total_customers": int(customers["customer_id"].nunique()),
        "active": active,
        "repeat": repeat,
        "aov": round(total_revenue / revenue_orders, 2),
        "repeat_rate": round(100 * repeat / active, 1),
        "activation_rate": round(100 * active / len(customers), 1),
        "avg_customer_value": round(total_revenue / active, 2),
    }

    # ---------------- Page 1 ----------------
    monthly = rev.groupby(fmt_month(rev["order_date"]))["net_revenue"].sum()
    monthly_trend = {"labels": list(monthly.index), "values": [round(v, 2) for v in monthly.values]}

    cat_rev = rev.groupby("category")["net_revenue"].sum().sort_values(ascending=False)
    category = {"labels": list(cat_rev.index), "values": [round(v, 2) for v in cat_rev.values]}

    top_products = (rev.groupby("product_name")
                      .agg(revenue=("net_revenue", "sum"), units=("quantity", "sum"))
                      .sort_values("revenue", ascending=False).head(10).reset_index())
    top_products = {"names": top_products["product_name"].tolist(),
                    "revenue": [round(v, 2) for v in top_products["revenue"]],
                    "units": top_products["units"].tolist()}

    country_rev = rev.groupby("country")["net_revenue"].sum().sort_values(ascending=False).head(12)
    country = {"labels": list(country_rev.index), "values": [round(v, 2) for v in country_rev.values]}

    status = orders["order_status"].value_counts()
    status_dist = {"labels": list(status.index), "values": [int(v) for v in status.values]}

    # ---------------- Page 2 ----------------
    seg_order = ["Champions", "Loyal Customers", "Potential Loyalists", "New Customers",
                 "Cannot Lose Them", "At Risk", "Lost Customers", "Hibernating"]
    seg = rfm.groupby("segment").agg(customers=("customer_id", "nunique"),
                                     revenue=("monetary", "sum")).reindex(seg_order)
    seg_dist = {"labels": seg_order, "values": [int(v) for v in seg["customers"]]}
    seg_rev = {"labels": seg_order, "values": [round(v, 2) for v in seg["revenue"]]}

    # spending distribution (log bins)
    clv = rev.groupby("customer_id")["net_revenue"].sum()
    bins = np.logspace(np.log10(max(clv.min(), 1)), np.log10(clv.max()), 16)
    hist, edges = np.histogram(clv, bins=bins)
    spend = {"labels": [f"${edges[i]:,.0f}" for i in range(len(edges) - 1)],
             "values": [int(h) for h in hist]}

    # new vs returning
    first = orders.groupby("customer_id")["order_date"].min().rename("first")
    oo = orders.merge(first, on="customer_id")
    oo["type"] = np.where(fmt_month(oo["order_date"]) == fmt_month(oo["first"]), "New", "Returning")
    nv = (oo.groupby([fmt_month(oo["order_date"]), "type"])["customer_id"]
            .nunique().unstack(fill_value=0))
    months = list(nv.index)
    new_vs_returning = {"labels": months,
                        "new": [int(v) for v in nv["New"]],
                        "returning": [int(v) for v in nv["Returning"]]}

    # top customers
    top_cust = (rev.groupby("customer_id")
                  .agg(revenue=("net_revenue", "sum"), orders=("order_id", "nunique"))
                  .sort_values("revenue", ascending=False).head(10).reset_index())
    top_cust = top_cust.merge(customers[["customer_id", "country", "customer_segment"]], on="customer_id")
    top_customers = top_cust[["customer_id", "country", "customer_segment", "orders", "revenue"]].to_dict("records")
    for r in top_customers:
        r["revenue"] = round(r["revenue"], 2)

    # ---------------- Page 3 ----------------
    bottom_products = (rev.groupby("product_name")
                         .agg(revenue=("net_revenue", "sum"))
                         .sort_values("revenue").head(10).reset_index())
    bottom_products = {"names": bottom_products["product_name"].tolist(),
                       "revenue": [round(v, 2) for v in bottom_products["revenue"]]}

    cat_units = rev.groupby("category").agg(revenue=("net_revenue", "sum"),
                                            units=("quantity", "sum")).sort_values("revenue", ascending=False)
    category_units = {"labels": list(cat_units.index), "units": [int(v) for v in cat_units["units"]]}

    # scatter: units vs revenue per product
    scatter = (rev.groupby(["product_id", "category"])
                 .agg(units=("quantity", "sum"), revenue=("net_revenue", "sum")).reset_index())
    scatter_pts = {"points": [{"x": int(r["units"]), "y": round(r["revenue"], 2),
                               "category": r["category"]} for _, r in scatter.iterrows()]}

    # ---------------- Page 4 ----------------
    cohort_labels = list(cohort["cohort_month"])
    cohort_cols = [int(c) for c in cohort.columns[1:]]
    cohort_matrix = cohort.iloc[:, 1:].round(1).values.tolist()

    pooled = cohort.iloc[:, 1:].mean(axis=0)
    pooled_curve = {"labels": [int(c) for c in cohort.columns[1:]],
                    "values": [round(v, 1) for v in pooled.values]}

    first_m = rev.groupby("customer_id")["order_date"].min()
    cohort_sizes = first_m.dt.to_period("M").astype(str).value_counts().sort_index()
    cohort_size_data = {"labels": list(cohort_sizes.index), "values": [int(v) for v in cohort_sizes.values]}

    at_risk = seg.loc[["Cannot Lose Them", "At Risk", "Hibernating"], "customers"]
    at_risk_data = {"labels": list(at_risk.index), "values": [int(v) for v in at_risk.values]}

    return {
        "kpi": kpi,
        "monthly_trend": monthly_trend,
        "category": category,
        "top_products": top_products,
        "country": country,
        "status_dist": status_dist,
        "seg_dist": seg_dist,
        "seg_rev": seg_rev,
        "spend": spend,
        "new_vs_returning": new_vs_returning,
        "top_customers": top_customers,
        "bottom_products": bottom_products,
        "category_units": category_units,
        "scatter_pts": scatter_pts,
        "cohort_matrix": cohort_matrix,
        "cohort_labels": cohort_labels,
        "cohort_cols": cohort_cols,
        "pooled_curve": pooled_curve,
        "cohort_size": cohort_size_data,
        "at_risk": at_risk_data,
    }


HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>E-Commerce Customer Intelligence Dashboard</title>
<style>
  :root {
    --bg: #f4f6f9; --card: #ffffff; --ink: #1c2333; --muted: #66707f;
    --line: #e6eaf0; --blue: #2c7be5; --orange: #f2994a; --teal: #16b3a4;
  }
  * { box-sizing: border-box; }
  body { margin:0; font-family: 'Segoe UI', -apple-system, Roboto, Helvetica, Arial, sans-serif;
         background: var(--bg); color: var(--ink); }
  .topbar { background: #14202e; color:#fff; padding: 16px 28px; display:flex;
            align-items:baseline; gap:14px; }
  .topbar h1 { margin:0; font-size:20px; font-weight:600; letter-spacing:.2px; }
  .topbar .sub { color:#9fb0c3; font-size:13px; }
  .tabs { display:flex; gap:6px; padding:14px 28px 0; flex-wrap:wrap; }
  .tab { padding:10px 18px; border-radius:8px 8px 0 0; cursor:pointer; font-weight:600;
         font-size:14px; color:var(--muted); background:transparent; border:1px solid transparent; }
  .tab.active { background:var(--card); color:var(--blue); border:1px solid var(--line); border-bottom-color:var(--card); }
  .tab:hover { color:var(--blue); }
  .page { display:none; padding:18px 28px 40px; }
  .page.active { display:block; }
  .kpi-row { display:grid; grid-template-columns:repeat(5,1fr); gap:14px; margin-bottom:18px; }
  .kpi { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px 18px; }
  .kpi .label { font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.4px; }
  .kpi .value { font-size:26px; font-weight:700; margin-top:6px; }
  .kpi .delta { font-size:12px; margin-top:4px; color:var(--muted); }
  .grid { display:grid; gap:14px; }
  .g2 { grid-template-columns: 1.6fr 1fr; }
  .g3 { grid-template-columns: repeat(3,1fr); }
  .card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px; }
  .card h3 { margin:0 0 4px; font-size:15px; font-weight:600; }
  .card .hint { color:var(--muted); font-size:12px; margin-bottom:10px; }
  .chart { position:relative; height:300px; }
  .chart.tall { height:340px; }
  table.data { width:100%; border-collapse:collapse; font-size:13px; }
  table.data th, table.data td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--line); }
  table.data th { color:var(--muted); font-weight:600; font-size:12px; text-transform:uppercase; letter-spacing:.3px; }
  table.data td.num, table.data th.num { text-align:right; font-variant-numeric: tabular-nums; }
  .heatmap-wrap { overflow:auto; max-height:460px; }
  table.heat { border-collapse:collapse; font-size:11px; }
  table.heat th, table.heat td { padding:3px 5px; text-align:center; border:1px solid #fff; }
  table.heat th { background:#eef1f5; color:var(--muted); font-weight:600; position:sticky; top:0; }
  table.heat td.rowhead { text-align:left; font-weight:600; color:var(--muted); background:#eef1f5; }
  .foot { padding:0 28px 30px; color:var(--muted); font-size:12px; }
  @media (max-width:900px){ .kpi-row{grid-template-columns:repeat(2,1fr)} .g2,.g3{grid-template-columns:1fr} }
</style>
</head>
<body>
<div class="topbar">
  <h1>E-Commerce Customer Intelligence</h1>
  <span class="sub">Revenue &amp; Customer Analytics · 2024–2025 · live mock of the Power BI design</span>
</div>
<div class="tabs">
  <div class="tab active" data-p="p1">Executive Overview</div>
  <div class="tab" data-p="p2">Customer Intelligence</div>
  <div class="tab" data-p="p3">Product &amp; Sales</div>
  <div class="tab" data-p="p4">Customer Retention</div>
</div>

<!-- ============ PAGE 1 ============ -->
<div class="page active" id="p1">
  <div class="kpi-row">
    <div class="kpi"><div class="label">Total Revenue</div><div class="value" id="k1"></div><div class="delta">net of discounts &amp; returns</div></div>
    <div class="kpi"><div class="label">Revenue Orders</div><div class="value" id="k2"></div><div class="delta">delivered + shipped + processing</div></div>
    <div class="kpi"><div class="label">Active Customers</div><div class="value" id="k3"></div><div class="delta" id="k3d"></div></div>
    <div class="kpi"><div class="label">Avg Order Value</div><div class="value" id="k4"></div><div class="delta">per revenue order</div></div>
    <div class="kpi"><div class="label">Repeat Customer Rate</div><div class="value" id="k5"></div><div class="delta">of active customers</div></div>
  </div>
  <div class="grid g2">
    <div class="card"><h3>Monthly Net Revenue</h3><div class="hint">Q4 spike, Q1 trough — plan inventory &amp; spend ahead of Nov–Dec</div><div class="chart tall"><canvas id="c-monthly"></canvas></div></div>
    <div class="card"><h3>Order Status</h3><div class="hint">Revenue excludes Cancelled &amp; Returned (8.2% / 8.9%)</div><div class="chart"><canvas id="c-status"></canvas></div></div>
  </div>
  <div class="grid g2">
    <div class="card"><h3>Revenue by Category</h3><div class="hint">Electronics ≈ 46% of all revenue</div><div class="chart"><canvas id="c-category"></canvas></div></div>
    <div class="card"><h3>Revenue by Country (top 12)</h3><div class="hint">United States ≈ 33% — single-market concentration risk</div><div class="chart"><canvas id="c-country"></canvas></div></div>
  </div>
  <div class="card" style="margin-top:14px"><h3>Top 10 Products by Revenue</h3><div class="hint">One product (Sony Laptop) ≈ 5% of total revenue</div>
    <table class="data"><thead><tr><th>#</th><th>Product</th><th class="num">Units</th><th class="num">Revenue</th></tr></thead><tbody id="t-top"></tbody></table>
  </div>
</div>

<!-- ============ PAGE 2 ============ -->
<div class="page" id="p2">
  <div class="kpi-row">
    <div class="kpi"><div class="label">Active Customers</div><div class="value" id="k6"></div><div class="delta">≥ 1 order</div></div>
    <div class="kpi"><div class="label">Repeat Customers</div><div class="value" id="k7"></div><div class="delta">≥ 2 orders</div></div>
    <div class="kpi"><div class="label">Avg Customer Value</div><div class="value" id="k8"></div><div class="delta">lifetime net revenue / active</div></div>
    <div class="kpi"><div class="label">Dormant</div><div class="value" id="k9"></div><div class="delta">registered, never ordered</div></div>
    <div class="kpi"><div class="label">Activation Rate</div><div class="value" id="k10"></div><div class="delta">of registered customers</div></div>
  </div>
  <div class="grid g2">
    <div class="card"><h3>RFM Segment Distribution</h3><div class="hint">Lost (979) is the largest group; Champions (605) the most valuable</div><div class="chart tall"><canvas id="c-segdist"></canvas></div></div>
    <div class="card"><h3>Revenue by RFM Segment</h3><div class="hint">Champions = 45% of revenue from 15% of customers</div><div class="chart tall"><canvas id="c-segrev"></canvas></div></div>
  </div>
  <div class="grid g2">
    <div class="card"><h3>New vs Returning Customers</h3><div class="hint">Acquisition cooling; returning base growing</div><div class="chart tall"><canvas id="c-newret"></canvas></div></div>
    <div class="card"><h3>Customer Spending Distribution</h3><div class="hint">Log axis — mean $834 vs median $410 (whales pull the mean up)</div><div class="chart tall"><canvas id="c-spend"></canvas></div></div>
  </div>
  <div class="card" style="margin-top:14px"><h3>Top 10 Customers</h3><div class="hint">VIP retention targets</div>
    <table class="data"><thead><tr><th>Customer</th><th>Country</th><th>Segment</th><th class="num">Orders</th><th class="num">Revenue</th></tr></thead><tbody id="t-topcust"></tbody></table>
  </div>
</div>

<!-- ============ PAGE 3 ============ -->
<div class="page" id="p3">
  <div class="grid g2">
    <div class="card"><h3>Top 10 Products by Revenue</h3><div class="hint">High-ticket Electronics dominate</div><div class="chart tall"><canvas id="c-top10"></canvas></div></div>
    <div class="card"><h3>Bottom 10 Products by Revenue</h3><div class="hint">Low-margin grocery/beauty — clearance candidates</div><div class="chart tall"><canvas id="c-bot10"></canvas></div></div>
  </div>
  <div class="grid g2">
    <div class="card"><h3>Revenue vs Units by Category</h3><div class="hint">Electronics = revenue engine; Clothing/Beauty = volume engine</div><div class="chart tall"><canvas id="c-catunits"></canvas></div></div>
    <div class="card"><h3>Product Map: Units vs Revenue</h3><div class="hint">Each dot = a product (log scales)</div><div class="chart tall"><canvas id="c-scatter"></canvas></div></div>
  </div>
</div>

<!-- ============ PAGE 4 ============ -->
<div class="page" id="p4">
  <div class="grid g2">
    <div class="card"><h3>Cohort Retention Matrix (%)</h3><div class="hint">Rows = first-purchase month, columns = months since. Month-1 drop is the key lever.</div>
      <div class="heatmap-wrap"><table class="heat" id="t-cohort"></table></div>
    </div>
    <div>
      <div class="card"><h3>Pooled Retention Curve</h3><div class="hint">Average retention by month of life</div><div class="chart"><canvas id="c-pooled"></canvas></div></div>
      <div class="card" style="margin-top:14px"><h3>Cohort Size (new customers)</h3><div class="hint">Acquisition shrinking through 2025</div><div class="chart"><canvas id="c-cohortsize"></canvas></div></div>
    </div>
  </div>
  <div class="card" style="margin-top:14px"><h3>At-Risk Segments</h3><div class="hint">High-value or drifting customers needing retention</div><div class="chart" style="height:240px"><canvas id="c-atrisk"></canvas></div></div>
</div>

<div class="foot">Data: cleaned e-commerce dataset (32.9k transactions → 31.3k clean) · Python/Pandas · PostgreSQL · RFM &amp; cohort analysis · live mock of the Power BI design.</div>

<script src="chart.umd.min.js"></script>
<script>
const D = __DATA__;
const $ = id => document.getElementById(id);
const money = v => '$' + Number(v).toLocaleString('en-US', {maximumFractionDigits:0});
const money2 = v => '$' + Number(v).toLocaleString('en-US', {minimumFractionDigits:2, maximumFractionDigits:2});
const k = v => Number(v).toLocaleString('en-US');
const pct = v => Number(v).toFixed(1) + '%';
const BLUE='#2c7be5', ORANGE='#f2994a', TEAL='#16b3a4';
const GRID='rgba(102,112,127,0.15)';

Chart.defaults.font.family = "'Segoe UI', Roboto, sans-serif";
Chart.defaults.color = '#66707f';

function line(id, labels, values, opts={}) {
  new Chart($(id), { type:'line', data:{ labels, datasets:[{
    data: values, borderColor: opts.color||BLUE, backgroundColor: opts.color||BLUE,
    fill: opts.fill??true, tension:0.3, pointRadius:2, pointBackgroundColor:'#fff',
    pointBorderColor: opts.color||BLUE, borderWidth:2 }]},
    options:{ responsive:true, maintainAspectRatio:false,
      plugins:{ legend:{display:false} },
      scales:{ x:{grid:{display:false}}, y:{grid:{color:GRID},
        ticks:{ callback: opts.money? (v)=>'$'+(v/1000).toFixed(0)+'k' : undefined } } } } });
}
function bar(id, labels, values, opts={}) {
  new Chart($(id), { type:'bar', data:{ labels, datasets:[{
    data: values, backgroundColor: opts.color||BLUE, borderRadius:4, barPercentage:0.75 }]},
    options:{ indexAxis: opts.h??false, responsive:true, maintainAspectRatio:false,
      plugins:{ legend:{display:false} },
      scales:{ x:{grid:{display:false}, ticks:{ maxRotation: opts.rot??45, minRotation: opts.rot??45, autoSkip:false, font:{size: opts.fs??11} }},
               y:{grid:{color:GRID}, ticks:{ callback: opts.money? (v)=>'$'+(v/1000).toFixed(0)+'k' : undefined } } } } });
}
function doughnut(id, labels, values, colors) {
  new Chart($(id), { type:'doughnut', data:{ labels, datasets:[{
    data: values, backgroundColor: colors, borderColor:'#fff', borderWidth:2 }]},
    options:{ responsive:true, maintainAspectRatio:false, cutout:'55%',
      plugins:{ legend:{ position:'right', labels:{ boxWidth:12, font:{size:11} } } } } });
}

// ---- tabs ----
document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => {
  document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
  document.querySelectorAll('.page').forEach(x => x.classList.remove('active'));
  t.classList.add('active'); $('p' + t.dataset.p.slice(1)).classList.add('active');
  window.dispatchEvent(new Event('resize'));
}));

// ---- PAGE 1 ----
$('k1').textContent = money(D.kpi.total_revenue);
$('k2').textContent = k(D.kpi.revenue_orders);
$('k3').textContent = k(D.kpi.active);
$('k3d').textContent = D.kpi.activation_rate + '% of ' + k(D.kpi.total_customers) + ' registered';
$('k4').textContent = money2(D.kpi.aov);
$('k5').textContent = pct(D.kpi.repeat_rate);
line('c-monthly', D.monthly_trend.labels, D.monthly_trend.values, {money:true});
doughnut('c-status', D.status_dist.labels, D.status_dist.values,
  ['#16b3a4','#2c7be5','#9aa4b5','#f2994a','#e66a5c']);
bar('c-category', D.category.labels, D.category.values, {money:true, fs:10});
bar('c-country', D.country.labels, D.country.values, {h:true, money:true, rot:0});
let topRows = D.top_products.names.map((n,i) => `<tr><td>${i+1}</td><td>${n}</td>
  <td class="num">${k(D.top_products.units[i])}</td><td class="num">${money(D.top_products.revenue[i])}</td></tr>`).join('');
$('t-top').innerHTML = topRows;

// ---- PAGE 2 ----
$('k6').textContent = k(D.kpi.active);
$('k7').textContent = k(D.kpi.repeat);
$('k8').textContent = money2(D.kpi.avg_customer_value);
$('k9').textContent = k(D.kpi.total_customers - D.kpi.active);
$('k10').textContent = pct(D.kpi.activation_rate);
const segColors = ['#2c7be5','#16b3a4','#5aa9e6','#9aa4b5','#e66a5c','#f2994a','#c9d1dc','#b9a7e0'];
bar('c-segdist', D.seg_dist.labels, D.seg_dist.values, {color:segColors, fs:10});
bar('c-segrev', D.seg_rev.labels, D.seg_rev.values, {color:segColors, money:true, fs:10});
new Chart($('c-newret'), { type:'line', data:{ labels:D.new_vs_returning.labels, datasets:[
  {label:'New', data:D.new_vs_returning.new, borderColor:ORANGE, backgroundColor:ORANGE, fill:false, tension:0.3, pointRadius:2},
  {label:'Returning', data:D.new_vs_returning.returning, borderColor:BLUE, backgroundColor:BLUE, fill:false, tension:0.3, pointRadius:2}]},
  options:{ responsive:true, maintainAspectRatio:false,
    plugins:{legend:{position:'top'}}, scales:{x:{grid:{display:false}}, y:{grid:{color:GRID}}} } });
bar('c-spend', D.spend.labels, D.spend.values, {color:TEAL, fs:9, rot:70});
let custRows = D.top_customers.map(r => `<tr><td>${r.customer_id}</td><td>${r.country}</td>
  <td>${r.customer_segment}</td><td class="num">${r.orders}</td><td class="num">${money(r.revenue)}</td></tr>`).join('');
$('t-topcust').innerHTML = custRows;

// ---- PAGE 3 ----
bar('c-top10', D.top_products.names, D.top_products.revenue, {h:true, money:true, rot:0});
bar('c-bot10', D.bottom_products.names, D.bottom_products.revenue, {h:true, money:true, rot:0});
new Chart($('c-catunits'), { type:'bar', data:{ labels:D.category.labels, datasets:[
  {label:'Revenue', data:D.category.values, backgroundColor:BLUE, yAxisID:'y', borderRadius:4},
  {label:'Units', data:D.category_units.units, backgroundColor:ORANGE, yAxisID:'y1', borderRadius:4}]},
  options:{ responsive:true, maintainAspectRatio:false,
    plugins:{legend:{position:'top'}},
    scales:{ x:{grid:{display:false}, ticks:{font:{size:10}}},
      y:{position:'left', grid:{color:GRID}, ticks:{callback:v=>'$'+(v/1000).toFixed(0)+'k'}},
      y1:{position:'right', grid:{display:false}} } } });
// scatter (log scales)
const catColor = {'Electronics':BLUE,'Home & Kitchen':TEAL,'Sports & Outdoors':ORANGE,'Clothing':'#e66a5c',
  'Toys & Games':'#5aa9e6','Beauty & Personal Care':'#b9a7e0','Books':'#9aa4b5','Grocery':'#f2c94c','Unknown':'#c9d1dc'};
const catNames = [...new Set(D.scatter_pts.points.map(p=>p.category))];
new Chart($('c-scatter'), { type:'scatter', data:{ datasets: catNames.map(cat=>({
    label:cat, data:D.scatter_pts.points.filter(p=>p.category===cat),
    backgroundColor:catColor[cat]||'#999', pointRadius:4 }))},
  options:{ responsive:true, maintainAspectRatio:false,
    plugins:{legend:{position:'right', labels:{boxWidth:10, font:{size:10}}}},
    scales:{ x:{type:'logarithmic', title:{display:true,text:'Units sold (log)'}, grid:{color:GRID}},
             y:{type:'logarithmic', title:{display:true,text:'Revenue (log)'}, grid:{color:GRID},
                ticks:{callback:v=>'$'+v.toLocaleString()} } } } });

// ---- PAGE 4 ----
(function(){
  const cols = D.cohort_cols, labels = D.cohort_labels, m = D.cohort_matrix;
  let html = '<thead><tr><th class="rowhead">Cohort</th>' + cols.map(c=>`<th>${c}</th>`).join('') + '</tr></thead><tbody>';
  labels.forEach((lab, i) => {
    html += `<tr><td class="rowhead">${lab}</td>` + m[i].map(v=>{
      const a = Math.min(v/100,1);
      const bg = v===0 ? '#f5f7fa' : `rgba(44,123,229,${(0.08+0.92*a).toFixed(2)})`;
      return `<td style="background:${bg};color:${a>0.55?'#fff':'#1c2333'}">${v===0?'':v}</td>`;
    }).join('') + '</tr>';
  });
  html += '</tbody>';
  $('t-cohort').innerHTML = html;
})();
line('c-pooled', D.pooled_curve.labels, D.pooled_curve.values, {color:TEAL, fill:false});
bar('c-cohortsize', D.cohort_size.labels, D.cohort_size.values, {color:ORANGE});
bar('c-atrisk', D.at_risk.labels, D.at_risk.values, {color:'#e66a5c', rot:0});
</script>
</body>
</html>
"""


def main() -> None:
    DASH.mkdir(parents=True, exist_ok=True)
    data = build_data()
    html = HTML.replace("__DATA__", json.dumps(data))
    (DASH / "index.html").write_text(html, encoding="utf-8")
    print(f"Wrote {DASH / 'index.html'}  ({len(html):,} bytes)")
    print("Serve with: python -m http.server 8000 --directory powerbi/dashboard")


if __name__ == "__main__":
    main()
