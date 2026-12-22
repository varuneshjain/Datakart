import { callApi } from "@/lib/api";

export type Numbers = {
  gross_sales: number;
  refunds: number;
  net_sales: number;
  gst: number;
  net_sales_excl_gst: number;
  orders: number;
  units: number;
  average_order_value: number | null;
  returned_units: number;
  delivered_units: number;
  return_rate: number | null;
  cancelled_units: number;
  rto_units: number;
};

export type QuickPeriod = "30d" | "90d" | "12m" | "all";

export type SalesReport = {
  is_demo: boolean;
  data_range: { first_day: string; last_day: string } | null;
  period: { start: string; end: string; quick: QuickPeriod | null };
  previous_period: { start: string; end: string };
  marketplace: string | null;
  totals: Numbers;
  previous_totals: Numbers;
  by_month: (Numbers & { month: string })[];
  by_marketplace: (Numbers & { marketplace_id: string; marketplace_name: string })[];
  by_category: (Numbers & { category: string })[];
  top_products: (Numbers & { style_code: string; product_name: string; category: string })[];
};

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
