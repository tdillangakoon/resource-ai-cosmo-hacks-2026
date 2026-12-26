import type { Lang } from "../api/types";

const LOCALES: Record<Lang, string> = { en: "en-GB", si: "si-LK", ta: "ta-LK" };
export const localeFor = (lang: string) => LOCALES[(lang as Lang) in LOCALES ? (lang as Lang) : "en"];

export function formatDate(iso: string, lang: string): string {
  return new Intl.DateTimeFormat(localeFor(lang), { day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));
}

export function formatRelative(iso: string, lang: string, now = Date.now()): string {
  const diffSec = Math.round((new Date(iso).getTime() - now) / 1000);
  const rtf = new Intl.RelativeTimeFormat(localeFor(lang), { numeric: "auto" });
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [["day", 86400], ["hour", 3600], ["minute", 60]]; // prettier-ignore
  for (const [unit, secs] of steps) if (Math.abs(diffSec) >= secs) return rtf.format(Math.round(diffSec / secs), unit);
  return rtf.format(0, "second");
}

export const formatNumber = (n: number, lang: string) => new Intl.NumberFormat(localeFor(lang)).format(n);
export const formatPercent = (r: number, lang: string) =>
  new Intl.NumberFormat(localeFor(lang), { style: "percent", maximumFractionDigits: 0 }).format(r);
export const formatMoney = (amount: number, currency: string, lang: string) =>
  new Intl.NumberFormat(localeFor(lang), { style: "currency", currency, maximumFractionDigits: 0 }).format(amount);
export const formatKm = (km: number) => (km < 10 ? km.toFixed(1) : String(Math.round(km)));

/** Rounded to ~110 m: precise enough to rank by distance, not precise enough to find a doorstep. */
export const roundCoord = (n: number) => Math.round(n * 1000) / 1000;
