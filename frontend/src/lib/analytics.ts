export type Numbers = {
  total_revenue: number;
  returns_value: number;
  rto_value: number;
  gst: number;
  net_sales: number;
  product_cost: number;
  gross_profit: number;
  gross_margin: number | null;
  /** null where costs cannot be split this way (categories and products). */
  expenses: number | null;
  net_profit: number | null;
  profit_margin: number | null;
  cost_coverage: number | null;
  total_orders: number;
  cancelled_orders: number;
  cancellation_rate: number | null;
  units_sold: number;
  average_order_value: number | null;
  returned_units: number;
  delivered_units: number;
  return_rate: number | null;
  shipped_units: number;
  rto_units: number;
  rto_rate: number | null;
  cancelled_units: number;
};

export type Totals = Numbers & {
  expenses_by_type: Record<string, number>;
  inventory_turnover: number | null;
  sales_growth: number | null;
};

export type QuickPeriod = "30d" | "90d" | "12m" | "all";

export type SalesReport = ReportBase & {
  totals: Totals;
  previous_totals: Numbers;
  by_month: (Numbers & { month: string; provisional: boolean })[];
  by_marketplace: (Numbers & { marketplace_id: string; marketplace_name: string })[];
  costs_not_tied_to_a_marketplace: number;
  by_category: (Numbers & { category: string })[];
  top_products: (Numbers & { style_code: string; product_name: string; category: string })[];
};

export const COST_NAMES: Record<string, string> = {
  commission: "Marketplace commission",
  shipping: "Shipping",
  return_shipping: "Return shipping",
  platform_fee: "Platform fees",
  advertising: "Advertising",
  return_writeoff: "Damaged returns written off",
  other: "Other costs",
};

export const QUICK_PERIODS: { id: QuickPeriod; label: string }[] = [
  { id: "30d", label: "30 days" },
  { id: "90d", label: "90 days" },
  { id: "12m", label: "12 months" },
  { id: "all", label: "All data" },
];

export const MARKETPLACES = [
  { id: "amazon", name: "Amazon" },
  { id: "flipkart", name: "Flipkart" },
  { id: "meesho", name: "Meesho" },
  { id: "myntra", name: "Myntra" },
  { id: "blinkit", name: "Blinkit" },
  { id: "zepto", name: "Zepto" },
];

function query(organizationId: string, period: QuickPeriod, marketplace: string): URLSearchParams {
  const params = new URLSearchParams({ organization_id: organizationId, period });
  if (marketplace) params.set("marketplace", marketplace);
  return params;
}

export function salesPath(organizationId: string, period: QuickPeriod, marketplace: string): string {
  return `/api/v1/analytics/sales?${query(organizationId, period, marketplace)}`;
}

// ------------------------------------------------------------ products and categories

/** What every report has, whatever else it holds. */
export type ReportBase = {
  is_demo: boolean;
  data_range: { first_day: string; last_day: string } | null;
  period: { start: string; end: string; quick: QuickPeriod | null };
  previous_period: { start: string; end: string };
  marketplace: string | null;
  /** True while customers can still return orders of the period. */
  provisional: boolean;
  return_window_days: number;
};

export type ScoreWeights = { net_sales: number; gross_margin: number; growth: number; return_rate: number };

export const DEFAULT_WEIGHTS: ScoreWeights = { net_sales: 40, gross_margin: 30, growth: 15, return_rate: 15 };

export type ProductRow = Numbers & {
  style_code: string;
  product_name: string;
  category: string;
  previous_net_sales: number;
  growth: number | null;
  stock_units: number | null;
  days_of_cover: number | null;
  score: number | null;
  score_parts: number;
};

export type ProductReport = ReportBase & {
  weights: ScoreWeights;
  thresholds: { min_units_for_margin: number; min_delivered_for_returns: number; slow_cover_days: number };
  stock_date: string | null;
  products: ProductRow[];
  lists: { best_sellers: string[]; slow_movers: string[]; high_margin: string[]; high_return: string[] };
};

export function productsPath(
  organizationId: string,
  period: QuickPeriod,
  marketplace: string,
  weights: ScoreWeights,
): string {
  const params = query(organizationId, period, marketplace);
  for (const [key, value] of Object.entries(weights)) params.set(`weight_${key}`, String(value));
  return `/api/v1/analytics/products?${params}`;
}

export type CategoryRow = Numbers & {
  category: string;
  previous_net_sales: number;
  growth: number | null;
  share_of_net_sales: number | null;
};

export type CategoryReport = ReportBase & {
  categories: CategoryRow[];
  trend: { month: string; net_sales: Record<string, number> }[];
};

export function categoriesPath(organizationId: string, period: QuickPeriod, marketplace: string): string {
  return `/api/v1/analytics/categories?${query(organizationId, period, marketplace)}`;
}

/** Numbers plus the costs tied to a product's own order items. */
export type WithOrderCosts = Numbers & {
  order_costs: number;
  after_order_costs: number;
  after_order_costs_margin: number | null;
};

export type ProductDetail = ReportBase & {
  product: { style_code: string; product_name: string; category: string };
  weights: ScoreWeights;
  totals: WithOrderCosts & { growth: number | null };
  previous_totals: Numbers;
  score: {
    value: number | null;
    parts_used: number;
    breakdown: Record<keyof ScoreWeights, number | null>;
    rank: number | null;
    out_of: number;
  };
  stock_date: string | null;
  stock_units: number | null;
  days_of_cover: number | null;
  by_month: (Numbers & { month: string })[];
  by_marketplace: (WithOrderCosts & { marketplace_id: string; marketplace_name: string })[];
  variants: (WithOrderCosts & {
    sku: string;
    size: string;
    colour: string;
    mrp: number;
    unit_cost: number | null;
    stock_units: number | null;
    days_of_cover: number | null;
  })[];
};

export function productPath(
  organizationId: string,
  styleCode: string,
  period: QuickPeriod,
  marketplace: string,
): string {
  return `/api/v1/analytics/products/${encodeURIComponent(styleCode)}?${query(organizationId, period, marketplace)}`;
}

export type SegmentName = "Champions" | "Loyal" | "Promising" | "At risk" | "Hibernating";

export type CustomerRow = {
  customer: string;
  marketplace_id: string;
  city: string | null;
  state: string | null;
  recency_days: number;
  orders_365: number;
  orders_ever: number;
  net_sales_365: number;
  r: number;
  f: number;
  m: number;
  segment: SegmentName;
  cluster?: number;
};

export type SegmentReport = ReportBase & {
  reference_day: string;
  rules: {
    lookback_days: number;
    recency_days: [number, number][];
    frequency_orders: [number, number][];
    monetary: string;
  };
  customers_count: number;
  segments: {
    name: SegmentName;
    rule: string;
    meaning: string;
    action: string;
    customers: number;
    share: number | null;
    net_sales_365: number;
    average_recency_days: number | null;
    average_orders_365: number | null;
  }[];
  kmeans: {
    chosen_clusters: number;
    tried: { k: number; silhouette: number; stability: number }[];
    agreement_with_rules: number;
    clusters: {
      cluster: number;
      customers: number;
      average_recency_days: number;
      average_orders_365: number;
      average_net_sales_365: number;
      segments: Record<SegmentName, number>;
    }[];
  } | null;
  customers: CustomerRow[];
};

/** Customer segments on the last day with data. The period buttons do not apply. */
export function segmentsPath(organizationId: string, marketplace: string): string {
  const params = new URLSearchParams({ organization_id: organizationId });
  if (marketplace) params.set("marketplace", marketplace);
  return `/api/v1/customers/segments?${params}`;
}

export type RiskLevel = "High" | "Medium" | "Low";

type ModelScores = { pr_auc: number; roc_auc: number; brier: number; top_decile_lift: number };

export type ChurnReport = ReportBase & {
  model: {
    plan: { train: string[]; test: string };
    train_rows: number;
    test_counts: { churned: number; stayed: number };
    metrics: { simple_rule: ModelScores; logistic_regression: ModelScores; random_forest: ModelScores };
    chosen_model: "logistic_regression" | "random_forest";
    features: string[];
    shown: boolean;
    why: string;
    calibration: { customers: number; predicted: number; actual: number }[];
  } | null;
  levels: Partial<Record<RiskLevel, { customers: number; spend_365: number }>>;
  lost_customers: number;
  customers: {
    customer: string;
    marketplace_id: string;
    city: string | null;
    recency_days: number;
    orders_365: number;
    spend_365: number;
    probability: number | null;
    level: RiskLevel;
    reasons: string[];
  }[];
};

export function churnPath(organizationId: string, marketplace: string): string {
  const params = new URLSearchParams({ organization_id: organizationId });
  if (marketplace) params.set("marketplace", marketplace);
  return `/api/v1/customers/churn?${params}`;
}
