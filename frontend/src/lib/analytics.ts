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
  by_marketplace: (Numbers & {
    marketplace_id: string;
    marketplace_name: string;
  })[];
  costs_not_tied_to_a_marketplace: number;
  by_category: (Numbers & { category: string })[];
  top_products: (Numbers & {
    style_code: string;
    product_name: string;
    category: string;
  })[];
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

function query(
  organizationId: string,
  period: QuickPeriod,
  marketplace: string,
): URLSearchParams {
  const params = new URLSearchParams({
    organization_id: organizationId,
    period,
  });
  if (marketplace) params.set("marketplace", marketplace);
  return params;
}

export function salesPath(
  organizationId: string,
  period: QuickPeriod,
  marketplace: string,
): string {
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

export type ScoreWeights = {
  net_sales: number;
  gross_margin: number;
  growth: number;
  return_rate: number;
};

export const DEFAULT_WEIGHTS: ScoreWeights = {
  net_sales: 40,
  gross_margin: 30,
  growth: 15,
  return_rate: 15,
};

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
  thresholds: {
    min_units_for_margin: number;
    min_delivered_for_returns: number;
    slow_cover_days: number;
  };
  stock_date: string | null;
  products: ProductRow[];
  lists: {
    best_sellers: string[];
    slow_movers: string[];
    high_margin: string[];
    high_return: string[];
  };
};

export function productsPath(
  organizationId: string,
  period: QuickPeriod,
  marketplace: string,
  weights: ScoreWeights,
): string {
  const params = query(organizationId, period, marketplace);
  for (const [key, value] of Object.entries(weights))
    params.set(`weight_${key}`, String(value));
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

export function categoriesPath(
  organizationId: string,
  period: QuickPeriod,
  marketplace: string,
): string {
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
  by_marketplace: (WithOrderCosts & {
    marketplace_id: string;
    marketplace_name: string;
  })[];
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

export type SegmentName =
  "Champions" | "Loyal" | "Promising" | "At risk" | "Hibernating";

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
export function segmentsPath(
  organizationId: string,
  marketplace: string,
): string {
  const params = new URLSearchParams({ organization_id: organizationId });
  if (marketplace) params.set("marketplace", marketplace);
  return `/api/v1/customers/segments?${params}`;
}

export type RiskLevel = "High" | "Medium" | "Low";

type ModelScores = {
  pr_auc: number;
  roc_auc: number;
  brier: number;
  top_decile_lift: number;
};

export type ChurnReport = ReportBase & {
  model: {
    plan: { train: string[]; test: string };
    train_rows: number;
    test_counts: { churned: number; stayed: number };
    metrics: {
      simple_rule: ModelScores;
      logistic_regression: ModelScores;
      random_forest: ModelScores;
    };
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

export type ForecastMeasure = "units" | "value";

export type ForecastModelScores = {
  key: string;
  name: string;
  kind: "baseline" | "candidate";
  wape: number | null;
  mase: number | null;
  total_error: number | null;
  coverage: number | null;
};

type Range = { forecast: number; low: number | null; high: number | null };

export type SeriesForecast = {
  status: "tested" | "not_tested";
  why: string;
  chosen_model: string;
  models: ForecastModelScores[];
  folds: number;
  first_test_day?: string;
  history: { day: string; actual: number }[];
  forecast: ({ day: string } & Range)[];
  next_30_days: Range;
};

export type DemandForecastReport = ReportBase & {
  forecast: {
    measure: ForecastMeasure;
    horizon_days: number;
    total: SeriesForecast;
    categories: ({ category: string } & SeriesForecast)[];
  } | null;
};

/** Daily demand forecast for the whole business and each category. The period buttons do not apply. */
export function demandForecastPath(
  organizationId: string,
  marketplace: string,
  measure: ForecastMeasure,
): string {
  const params = new URLSearchParams({
    organization_id: organizationId,
    measure,
  });
  if (marketplace) params.set("marketplace", marketplace);
  return `/api/v1/forecasts/demand?${params}`;
}

export type ProductForecastRow = {
  style_code: string;
  product_name: string;
  category: string | null;
  status: "forecast" | "untested" | "insufficient_data";
  weeks_of_history: number;
  average_per_week: number;
  stockout_weeks: number;
  history: { week_end: string; units: number | null; stockout: boolean }[];
  forecast: ({ week_end: string } & Range)[];
  next_4_weeks: Range | null;
};

export type ProductForecastReport = ReportBase & {
  forecast: {
    weeks_ahead: number;
    last_week_end: string;
    stock_history_available: boolean;
    rules: {
      min_units_per_week: number;
      min_history_weeks: number;
      in_stock_share: number;
    };
    model: {
      tested: boolean;
      chosen_model: string;
      why: string;
      models: ForecastModelScores[];
      folds: number;
    };
    counts: { forecast: number; untested: number; insufficient_data: number };
    products: ProductForecastRow[];
  } | null;
};

/** Weekly forecast per product. Stock is shared across marketplaces, so there is no marketplace choice. */
export function productForecastPath(organizationId: string): string {
  return `/api/v1/forecasts/products?${new URLSearchParams({ organization_id: organizationId })}`;
}

export type StockStatus =
  "out_of_stock" | "reorder" | "overstock" | "ok" | "no_stock_data";

export type StockSettings = {
  lead_time_days: number;
  lead_time_sd_days: number;
  service_level: number;
  overstock_days: number;
};

export type StockRow = {
  style_code: string;
  product_name: string;
  category: string | null;
  forecast_status: ProductForecastRow["status"];
  method: "formula" | "minimum";
  on_hand: number;
  daily_demand: number;
  daily_demand_sd: number;
  safety_stock: number | null;
  reorder_point: number;
  days_of_cover: number | null;
  runs_out_before_restock: boolean;
  status: StockStatus;
  suggested_order: number | null;
  excess_units: number | null;
  excess_value: number | null;
  stock_value: number;
  variants: number;
  variants_out: string[];
};

/** Where the settings a report used came from: saved by the business, or the defaults; and
 * whether this view tried other values without saving them. */
export type StockSettingsUsed = StockSettings & {
  z: number;
  source: "saved" | "default";
  changed_here: boolean;
};

export type StockReport = ReportBase & {
  inventory: {
    settings: StockSettingsUsed;
    stock_updated_at: string | null;
    demand_from: string;
    summary: Record<StockStatus, { products: number; stock_value: number }> & {
      overstock: { excess_value: number };
      sizes_out: { products: number; variants: number };
    };
    products: StockRow[];
  } | null;
};

/** The limits the backend and database accept, with labels, for every stock settings form. */
export const STOCK_FIELDS: {
  key: keyof StockSettings;
  label: string;
  min: number;
  max: number;
  step: number;
}[] = [
  {
    key: "lead_time_days",
    label: "Lead time (days)",
    min: 1,
    max: 180,
    step: 0.5,
  },
  {
    key: "lead_time_sd_days",
    label: "Lead time varies by ± (days)",
    min: 0,
    max: 60,
    step: 0.5,
  },
  {
    key: "service_level",
    label: "Service level (%)",
    min: 80,
    max: 99.9,
    step: 0.1,
  },
  {
    key: "overstock_days",
    label: "Overstock after (days of stock)",
    min: 30,
    max: 365,
    step: 1,
  },
];

export type StockSettingsReport = {
  settings: StockSettings;
  defaults: StockSettings;
  saved: { updated_at: string; updated_by: string } | null;
  can_edit: boolean;
};

export function stockSettingsPath(organizationId: string): string {
  return `/api/v1/organizations/${organizationId}/stock-settings`;
}

/**
 * Reorder points and stock alerts. Stock is shared across marketplaces, so there is no marketplace choice.
 * Without `tried` the business's saved settings are used; `tried` values are for this view only.
 */
export function stockPath(
  organizationId: string,
  tried: StockSettings | null,
): string {
  const params = new URLSearchParams({ organization_id: organizationId });
  for (const [key, value] of Object.entries(tried ?? {}))
    params.set(key, String(value));
  return `/api/v1/inventory?${params}`;
}

export type PricingStatus =
  | "below_break_even"
  | "never_profitable"
  | "thin"
  | "ok"
  | "cost_missing"
  | "too_few_sales";

export type PriceSensitivity = {
  status: "clear" | "unclear" | "not_enough_data";
  price_levels: number;
  elasticity: number | null;
  low: number | null;
  high: number | null;
  weeks: number;
};

export type PricingRow = {
  style_code: string;
  product_name: string;
  category: string;
  units: number;
  revenue: number;
  net_sales: number;
  profit: number;
  average_price: number | null;
  list_price: number | null;
  discount: number | null;
  lowest_price: number | null;
  highest_price: number | null;
  margin: number | null;
  profit_per_unit: number | null;
  kept_share: number | null;
  commission_share: number | null;
  fixed_cost_per_unit: number | null;
  break_even_price: number | null;
  headroom: number | null;
  max_discount: number | null;
  status: PricingStatus;
  sensitivity: PriceSensitivity;
};

export type PricingReport = ReportBase & {
  products: PricingRow[];
  counts: Record<PricingStatus, number>;
  rules: {
    min_units: number;
    thin_headroom: number;
    sensitivity_weeks: number;
    min_price_levels: number;
    level_width: number;
    confidence: number;
  };
  sensitivity_period: { start: string; end: string };
};

export function pricingPath(
  organizationId: string,
  period: QuickPeriod,
  marketplace: string,
): string {
  return `/api/v1/analytics/pricing?${query(organizationId, period, marketplace)}`;
}

export type RecommendationKind =
  | "restock"
  | "poor_profitability"
  | "produce_more"
  | "produce_less"
  | "price_review"
  | "category_demand"
  | "retention";

export type RecommendationMetric = {
  label: string;
  value: number | string | null;
  unit: "units" | "rupees" | "percent" | "days" | "count" | "text";
};

export type Recommendation = {
  key: string;
  kind: RecommendationKind;
  subject: string;
  subject_name: string;
  title: string;
  reason: string;
  metrics: RecommendationMetric[];
  impact: string;
  impact_value: number | null;
  confidence: "High" | "Medium" | "Low";
  confidence_why: string;
  action: string;
  conflicts: string[];
  previous_decision?: {
    decision: Decision;
    decided_at: string;
    note: string | null;
  } | null;
  held_because?: string;
};

export type Decision = "accepted" | "dismissed" | "reopened";

export type DecisionRow = {
  recommendation_key: string;
  kind: RecommendationKind;
  title: string;
  decision: Decision;
  note: string | null;
  decided_at: string;
  decided_by: string;
};

export type RecommendationsReport = ReportBase & {
  recommendations: {
    open: Recommendation[];
    more: Partial<Record<RecommendationKind, number>>;
    counts: Record<RecommendationKind, number>;
    decided: Recommendation[];
    held_back: Recommendation[];
    history: DecisionRow[];
    can_decide: boolean;
    snooze_days: number;
    max_per_kind: number;
    lead_time_days: number;
    stock_settings: StockSettingsUsed;
  } | null;
};

/** `refresh` changes after a decision so the list loads again; the backend ignores it. */
export function recommendationsPath(
  organizationId: string,
  refresh: number,
): string {
  const params = new URLSearchParams({ organization_id: organizationId });
  if (refresh) params.set("refresh", String(refresh));
  return `/api/v1/recommendations?${params}`;
}
