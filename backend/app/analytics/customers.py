"""Customer segments: RFM rules, with K-Means alongside as a comparison.

Definitions are in docs/METRICS.md (section "Customers"). Only customer orders
count: Blinkit and Zepto purchase orders have no customer. An order counts if
at least one of its items was not cancelled or sent back (RTO).

RFM looks at each customer on one day, the reference day (the period's last day):
- Recency: days since their last order.
- Frequency: orders in the 365 days up to the reference day.
- Monetary: net sales in those 365 days.

The five segments come from fixed rules on the R and F scores, so anyone can
check why a customer is in a segment. K-Means gives no names: its clusters
have no guaranteed meaning, so it is shown only to compare with the rules.
"""

import math
from dataclasses import replace
from datetime import timedelta

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler
from sqlalchemy import text

from app.analytics.sales import ITEMS, Filters, money

LOOKBACK_DAYS = 365
# Recency score: days since the last order, at most this many days for each score.
RECENCY_DAYS = [(30, 5), (60, 4), (120, 3), (240, 2)]  # more than 240 days: 1
# Frequency score: orders in the last 365 days, at least this many for each score.
FREQUENCY_ORDERS = [(8, 5), (5, 4), (3, 3), (2, 2)]  # 0 or 1 order: 1
# K-Means needs enough customers to say anything.
MIN_CUSTOMERS_FOR_KMEANS = 50
CLUSTER_COUNTS = range(2, 7)
STABILITY_RUNS = 5
# The silhouette compares every customer with every other one, so its cost grows with the square
# of the count (9,400 customers: 5.5 seconds). Above this many it is measured on a fixed random
# sample of this size, which changes the score by about 0.01 and keeps the page fast.
SILHOUETTE_SAMPLE = 3000
STABLE_ENOUGH = 0.8

SEGMENTS = [
    {"name": "Champions", "rule": "Recency 4–5 and frequency 4–5",
     "meaning": "Bought recently and often.", "action": "Reward them; ask for reviews."},
    {"name": "Loyal", "rule": "Recency 3–5 and frequency 3–5, not Champions",
     "meaning": "Buy regularly.", "action": "Offer new arrivals and bundles."},
    {"name": "Promising", "rule": "Recency 3–5 and frequency 1–2",
     "meaning": "Bought recently, but not often yet.", "action": "Help them make a second order."},
    {"name": "At risk", "rule": "Recency 1–2 and frequency 3–5",
     "meaning": "Used to buy often, but not lately.", "action": "Win them back before they are lost."},
    {"name": "Hibernating", "rule": "Recency 1–2 and frequency 1–2",
     "meaning": "Bought rarely, and long ago.", "action": "Low priority; include in big sales only."},
]

CUSTOMERS = f"""
{ITEMS}
select
    i.customer_id,
    c.external_customer_ref,
    c.marketplace_id,
    c.city,
    c.state,
    max(i.order_day) filter (where i.counted) as last_order_day,
    count(distinct i.order_id) filter (where i.counted and i.order_day > :lookback_from) as orders_365,
    coalesce(sum(i.quantity * i.unit_selling_price - i.refund - i.item_gst)
             filter (where i.counted and i.order_day > :lookback_from), 0) as net_sales_365,
    count(distinct i.order_id) filter (where i.counted) as orders_ever
from items i
join app.customers c on c.organization_id = :org and c.id = i.customer_id
where i.order_type = 'consumer' and i.customer_id is not null
group by i.customer_id, c.external_customer_ref, c.marketplace_id, c.city, c.state
having count(*) filter (where i.counted) > 0
order by c.external_customer_ref
"""


def recency_score(days: int) -> int:
    for limit, score in RECENCY_DAYS:
        if days <= limit:
            return score
    return 1


def frequency_score(orders: int) -> int:
    for least, score in FREQUENCY_ORDERS:
        if orders >= least:
            return score
    return 1


def monetary_scores(values: list[float]) -> list[int]:
    """Five equal groups by net sales: 5 for the top fifth. Ties share the higher score."""
    n = len(values)
    order = sorted(range(n), key=lambda i: values[i])
    scores = [0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        score = math.ceil((j + 1) * 5 / n)  # position of the tie group's top, in fifths
        for k in range(i, j + 1):
            scores[order[k]] = score
        i = j + 1
    return scores


def segment(r: int, f: int) -> str:
    if r >= 4 and f >= 4:
        return "Champions"
    if r >= 3 and f >= 3:
        return "Loyal"
    if r >= 3:
        return "Promising"
    if f >= 3:
        return "At risk"
    return "Hibernating"


def kmeans_comparison(customers: list[dict]) -> dict | None:
    """K-Means on log recency, frequency and net sales. The cluster count is the one with
    the best silhouette among the stable ones (same clusters on 80% samples). For more than
    SILHOUETTE_SAMPLE customers the silhouette is measured on a fixed sample of them."""
    if len(customers) < MIN_CUSTOMERS_FOR_KMEANS:
        return None
    raw = np.array([[c["recency_days"], c["orders_365"], max(c["net_sales_365"], 0.0)] for c in customers])
    features = StandardScaler().fit_transform(np.log1p(raw))
    rng = np.random.default_rng(0)
    tried = []
    for k in CLUSTER_COUNTS:
        model = KMeans(n_clusters=k, n_init=10, random_state=0).fit(features)
        sample_size = SILHOUETTE_SAMPLE if len(features) > SILHOUETTE_SAMPLE else None
        silhouette = float(silhouette_score(features, model.labels_, sample_size=sample_size, random_state=0))
        agreement = []
        for _ in range(STABILITY_RUNS):
            sample = rng.choice(len(features), size=int(len(features) * 0.8), replace=False)
            again = KMeans(n_clusters=k, n_init=10, random_state=0).fit(features[sample])
            agreement.append(adjusted_rand_score(model.labels_, again.predict(features)))
        tried.append({"k": k, "silhouette": round(silhouette, 3), "stability": round(float(np.mean(agreement)), 3),
                      "labels": model.labels_})
    stable = [t for t in tried if t["stability"] >= STABLE_ENOUGH] or tried
    best = max(stable, key=lambda t: (t["silhouette"], -t["k"]))

    # Number the clusters 1, 2, … by average net sales, largest first, so the order is stable.
    labels = best["labels"]
    groups = []
    for label in range(best["k"]):
        members = [c for c, lab in zip(customers, labels) if lab == label]
        groups.append((label, members))
    groups.sort(key=lambda g: (-np.mean([c["net_sales_365"] for c in g[1]]), g[0]))
    clusters = []
    for number, (_, members) in enumerate(groups, start=1):
        for c in members:
            c["cluster"] = number
        counts = {s["name"]: 0 for s in SEGMENTS}
        for c in members:
            counts[c["segment"]] += 1
        clusters.append({
            "cluster": number,
            "customers": len(members),
            "average_recency_days": round(float(np.mean([c["recency_days"] for c in members])), 1),
            "average_orders_365": round(float(np.mean([c["orders_365"] for c in members])), 2),
            "average_net_sales_365": money(np.mean([c["net_sales_365"] for c in members])),
            "segments": counts,
        })
    return {
        "chosen_clusters": best["k"],
        "tried": [{key: t[key] for key in ("k", "silhouette", "stability")} for t in tried],
        "agreement_with_rules": round(float(adjusted_rand_score(
            [c["segment"] for c in customers], [c["cluster"] for c in customers])), 3),
        "clusters": clusters,
    }


def segment_report(session, filters: Filters, first_day) -> dict:
    """RFM on the period's last day, over all customer orders up to that day."""
    reference = filters.end
    history = replace(filters, start=first_day or reference)
    params = {**history.params(), "lookback_from": reference - timedelta(days=LOOKBACK_DAYS)}
    rows = session.execute(text(CUSTOMERS), params).mappings().all()

    customers = []
    for row in rows:
        recency = (reference - row["last_order_day"]).days
        customers.append({
            "customer": row["external_customer_ref"],
            "marketplace_id": row["marketplace_id"],
            "city": row["city"],
            "state": row["state"],
            "recency_days": recency,
            "orders_365": int(row["orders_365"]),
            "orders_ever": int(row["orders_ever"]),
            "net_sales_365": money(row["net_sales_365"]),
            "r": recency_score(recency),
            "f": frequency_score(int(row["orders_365"])),
        })
    for c, m in zip(customers, monetary_scores([c["net_sales_365"] for c in customers])):
        c["m"] = m
        c["segment"] = segment(c["r"], c["f"])

    total = len(customers)
    segments = []
    for info in SEGMENTS:
        members = [c for c in customers if c["segment"] == info["name"]]
        segments.append({
            **info,
            "customers": len(members),
            "share": round(len(members) * 100 / total, 1) if total else None,
            "net_sales_365": money(sum(c["net_sales_365"] for c in members)),
            "average_recency_days": round(sum(c["recency_days"] for c in members) / len(members), 1) if members else None,
            "average_orders_365": round(sum(c["orders_365"] for c in members) / len(members), 2) if members else None,
        })

    comparison = kmeans_comparison(customers)
    return {
        "reference_day": reference.isoformat(),
        "rules": {
            "lookback_days": LOOKBACK_DAYS,
            "recency_days": RECENCY_DAYS,
            "frequency_orders": FREQUENCY_ORDERS,
            "monetary": "Five equal groups by net sales in the last 365 days",
        },
        "customers_count": total,
        "segments": segments,
        "kmeans": comparison,
        "customers": sorted(customers, key=lambda c: (-c["net_sales_365"], c["customer"])),
    }
