import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import { Badge, Card, EmptyState, ErrorNotice, Loading, PageHeader, Select, Stat } from "../components/ui";
import { errorMessage } from "../lib/errors";
import { formatDate, formatMoney, formatNumber, formatPercent } from "../lib/format";

export default function Impact() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const [community, setCommunity] = useState("");
  const communities = useQuery({ queryKey: ["communities", "all"], queryFn: () => api.communities.list({ limit: 100 }) });
  const q = useQuery({ queryKey: ["impact", community], queryFn: () => api.impact(community || undefined) });
  const d = q.data;
  return (
    <>
      <PageHeader title={t("impact.title")} subtitle={t("impact.sub")} action={
        <Select aria-label={t("nav.communities")} value={community} onChange={(e) => setCommunity(e.target.value)} className="w-56">
          <option value="">{t("browse.allCommunities")}</option>
          {communities.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>} />
      {q.isLoading ? <Loading /> : q.isError || !d ? <ErrorNotice message={errorMessage(q.error, t)} onRetry={() => q.refetch()} /> : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Stat label={t("impact.itemsReused")} value={formatNumber(d.items_reused, lang)} hint={t("impact.exchangesHint", { count: d.completed_exchanges })} />
            <Stat label={t("impact.reuseRate")} value={d.reuse_rate == null ? "—" : formatPercent(d.reuse_rate, lang)} hint={t("impact.reuseRateHint")} />
            <Stat label={t("impact.purchasesAvoided")} value={formatNumber(d.purchases_avoided, lang)} hint={t("impact.selfReported")} />
            <Stat label={t("impact.estimatedSavings")} value={<span>{formatMoney(d.estimated_savings.amount, d.estimated_savings.currency, lang)} <Badge tone="amber">{t("impact.estimate")}</Badge></span>} />
            <Stat label={t("impact.activeListings")} value={formatNumber(d.active_listings, lang)} />
            <Stat label={t("impact.members")} value={formatNumber(d.members, lang)} />
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <h2 className="mb-4 font-semibold">{t("impact.weekly")}</h2>
              {d.weekly.length === 0 ? <EmptyState title={t("impact.noData")} /> : (
                <div className="h-64" data-testid="weekly-chart"><ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.weekly.map((w) => ({ ...w, label: formatDate(w.week, lang) }))}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="label" fontSize={12} /><YAxis allowDecimals={false} fontSize={12} /><Tooltip />
                    <Bar isAnimationActive={false} dataKey="items" name={t("impact.itemsReused")} fill="var(--color-brand-600)" radius={[4, 4, 0, 0]} />
                  </BarChart></ResponsiveContainer></div>
              )}
            </Card>
            <Card>
              <h2 className="mb-4 font-semibold">{t("impact.byCategory")}</h2>
              {d.by_category.length === 0 ? <EmptyState title={t("impact.noData")} /> : (
                <div className="h-64"><ResponsiveContainer width="100%" height="100%">
                  <BarChart layout="vertical" data={d.by_category.map((c) => ({ ...c, label: t(`category.${c.category}`) }))}>
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" allowDecimals={false} fontSize={12} /><YAxis type="category" dataKey="label" width={110} fontSize={12} /><Tooltip />
                    <Bar isAnimationActive={false} dataKey="items" name={t("impact.itemsReused")} fill="var(--color-brand-500)" radius={[0, 4, 4, 0]} />
                  </BarChart></ResponsiveContainer></div>
              )}
            </Card>
          </div>
          <Card>
            <h2 className="mb-2 font-semibold">{t("impact.howWeCount")}</h2>
            <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">{d.notes.map((n) => <li key={n}>{n}</li>)}</ul>
          </Card>
        </div>
      )}
    </>
  );
}
