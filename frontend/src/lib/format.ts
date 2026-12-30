const rupeeFormat = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});
const countFormat = new Intl.NumberFormat("en-IN");

/** ₹12,34,567 (Indian grouping, no paise). */
export function rupees(value: number): string {
  return rupeeFormat.format(value);
}

/** Short form for chart axes: ₹1.2 Cr, ₹12.3 L, ₹45K. */
export function shortRupees(value: number): string {
  const size = Math.abs(value);
  if (size >= 1e7) return `₹${trim(value / 1e7)} Cr`;
  if (size >= 1e5) return `₹${trim(value / 1e5)} L`;
  if (size >= 1e3) return `₹${trim(value / 1e3)}K`;
  return `₹${Math.round(value)}`;
}

function trim(value: number): string {
  return value.toFixed(1).replace(/\.0$/, "");
}

export function count(value: number): string {
  return countFormat.format(value);
}

const months = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

/** "2026-06" -> "Jun 2026". */
export function monthLabel(month: string): string {
  const [year, number] = month.split("-");
  return `${months[Number(number) - 1]} ${year}`;
}

/** "2026-06" -> "Jun 26" for narrow axes. */
export function shortMonth(month: string): string {
  const [year, number] = month.split("-");
  return `${months[Number(number) - 1]} ${year.slice(2)}`;
}

/** "2026-11-30" -> "30 Nov 2026". */
export function dayLabel(day: string): string {
  const [year, month, date] = day.split("-");
  return `${Number(date)} ${months[Number(month) - 1]} ${year}`;
}

/** 12.3% — or "Not available" when the number cannot be worked out (for example, nothing to divide by). */
export function percent(value: number | null): string {
  return value === null ? "Not available" : `${value.toFixed(1)}%`;
}

/** Shorter form for tables: "–" instead of "Not available". */
export function percentCell(value: number | null): string {
  return value === null ? "–" : `${value.toFixed(1)}%`;
}

/** A timestamp from the database, shown in IST: "26 Dec 2026, 10:55". */
export function istTime(iso: string, withTime = true): string {
  return new Date(iso).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}),
  });
}
