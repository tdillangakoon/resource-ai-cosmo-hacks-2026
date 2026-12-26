import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, ErrorNotice, Loading, Notice, PageHeader, Stat } from "../components/ui";
import { errorMessage } from "../lib/errors";

const COLORS: Record<string, string> = { static: "#64748b", random: "#cbd5e1", adaptive: "#2563eb", oracle: "#16a34a" };

export default function Learning() {
  const { t } = useTranslation();
  const toast = useToast();
  const metrics = useQuery({ queryKey: ["learning", "metrics"], queryFn: api.learning.metrics });
  const policy = useQuery({ queryKey: ["learning", "policy"], queryFn: api.learning.policy });
  const sim = useMutation({ mutationFn: () => api.learning.simulate(), onError: (e) => toast.push("error", errorMessage(e, t)) });
  if (metrics.isLoading || policy.isLoading) return <Loading />;
  if (metrics.isError || policy.isError || !metrics.data || !policy.data) return <ErrorNotice message={errorMessage(metrics.error ?? policy.error, t)} />;
  const m = metrics.data, p = policy.data, r = sim.data;
  const curve = r ? r.curves.steps.map((s, i) => ({ step: s, ...Object.fromEntries(["static", "random", "adaptive", "oracle"].map((k) => [k, r.curves[k][i]])) })) : [];

  return (
    <div className="space-y-6">
      <PageHeader title={t("learning.title")} subtitle={t("learning.sub")} action={<Badge tone={m.enabled ? "green" : "gray"}>{m.enabled ? t("learning.on") : t("learning.off")}</Badge>} />
      <Notice tone="amber">{m.caveat}</Notice>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label={t("learning.decisions")} value={m.decisions_total} hint={`${m.decisions_with_a_request} ${t("learning.withRequest")}`} />
        <Stat label={t("learning.rewards")} value={m.rewards_recorded} />
        <Stat label={t("learning.pending")} value={m.outcomes_pending} />
        <Stat label={t("learning.model")} value={<span className="text-base">{m.model_version ?? "—"}</span>} />
      </div>
      <Card><h2 className="mb-3 font-semibold">{t("learning.strategies")}</h2>
        <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-slate-500"><tr><th className="py-2">{t("learning.strategy")}</th><th>{t("learning.decisions")}</th><th>{t("learning.rewards")}</th><th>{t("learning.meanReward")}</th></tr></thead><tbody>
          {Object.entries(m.by_strategy).map(([k, v]) => <tr key={k} className="border-t border-slate-100"><td className="py-2 font-medium">{k}</td><td>{v.decisions}</td><td>{v.rewarded}</td><td>{v.mean_reward ?? "—"}</td></tr>)}
        </tbody></table></div>
        <p className="mt-3 text-xs text-slate-500">{p.note}</p>
      </Card>
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold">{t("learning.simulation")}</h2><Button loading={sim.isPending} onClick={() => sim.mutate()}>{t("learning.run")}</Button></div>
        <Notice tone="blue">{t("learning.syntheticNote")}</Notice>
        {r && (<>
          <Notice tone={r.verdict.includes("NOT") ? "amber" : "green"}><span className="font-medium">{r.verdict}</span></Notice>
          <div className="h-72"><ResponsiveContainer width="100%" height="100%"><LineChart data={curve}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="step" fontSize={12} /><YAxis domain={["auto", "auto"]} fontSize={12} /><Tooltip /><Legend />
            {["static", "random", "adaptive", "oracle"].map((k) => <Line isAnimationActive={false} key={k} type="monotone" dataKey={k} stroke={COLORS[k]} dot={false} strokeWidth={2} />)}</LineChart></ResponsiveContainer></div>
          <p className="text-xs text-slate-500">{r.disclaimer}</p>
        </>)}
      </Card>
    </div>
  );
}
