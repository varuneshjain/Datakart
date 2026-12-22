import { callApi } from "@/lib/api";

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

export type SalesReport = {
  is_demo: boolean;
  data_range: { first_day: string; last_day: string } | null;
  period: { start: string; end: string; quick: QuickPeriod | null };
  previous_period: { start: string; end: string };
  marketplace: string | null;
  provisional: boolean;
  return_window_days: number;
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

export async function loadSales(
  organizationId: string,
  period: QuickPeriod,
  marketplace: string,
): Promise<SalesReport> {
  const params = new URLSearchParams({ organization_id: organizationId, period });
  if (marketplace) params.set("marketplace", marketplace);
  return (await callApi(`/api/v1/analytics/sales?${params}`, {}, 20)).json();
}
