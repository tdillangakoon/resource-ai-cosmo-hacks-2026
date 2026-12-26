import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { ExchangeCard } from "../components/ExchangeCard";
import { EmptyState, ErrorNotice, Loading, PageHeader, Tabs } from "../components/ui";
import { errorMessage } from "../lib/errors";

export default function Requests() {
  const { t } = useTranslation();
  const [role, setRole] = useState<"requester" | "owner">("requester");
  const mine = useQuery({ queryKey: ["exchanges", "requester"], queryFn: () => api.exchanges.list({ role: "requester" }), refetchInterval: 30_000 });
  const incoming = useQuery({ queryKey: ["exchanges", "owner"], queryFn: () => api.exchanges.list({ role: "owner" }), refetchInterval: 30_000 });
  const q = role === "requester" ? mine : incoming;
  const waiting = incoming.data?.filter((x) => x.status === "pending").length ?? 0;
  return (
    <>
      <PageHeader title={t("nav.requests")} subtitle={t("requests.sub")} />
      <Tabs value={role} onChange={setRole} tabs={[{ id: "requester", label: t("requests.iAsked") }, { id: "owner", label: t("requests.askingMe"), badge: waiting }]} />
      {q.isLoading ? <Loading /> : q.isError ? <ErrorNotice message={errorMessage(q.error, t)} onRetry={() => q.refetch()} /> : !q.data?.length ? <EmptyState title={t(role === "requester" ? "requests.noneAsked" : "requests.noneIncoming")} /> : (
        <div className="space-y-4">{q.data.map((x) => <ExchangeCard key={x.id} exchange={x} />)}</div>
      )}
    </>
  );
}
