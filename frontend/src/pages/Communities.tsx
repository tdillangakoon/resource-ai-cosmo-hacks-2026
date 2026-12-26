import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Community } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { CommunityBadge, StatusBadge } from "../components/Badges";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, EmptyState, ErrorNotice, Input, Loading, PageHeader, Select } from "../components/ui";
import { errorMessage } from "../lib/errors";
import { formatNumber } from "../lib/format";

export function JoinControl({ community }: { community: Community }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const [code, setCode] = useState("");
  const [showCode, setShowCode] = useState(false);
  const join = useMutation({
    mutationFn: () => api.communities.join(community.id, code.trim() || undefined),
    onSuccess: (m) => {
      toast.push("success", m.status === "approved" ? t("community.joined") : t("community.pendingJoin"));
      void qc.invalidateQueries({ queryKey: ["communities"] });
    },
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  if (!user) return <Link to="/login" className="text-sm font-medium text-brand-800 underline">{t("community.loginToJoin")}</Link>;
  if (community.my_status === "approved") return <Badge tone="green">{t("community.member")}</Badge>;
  if (community.my_status === "pending") return <StatusBadge status="pending" />;
  if (community.my_status === "rejected") return <StatusBadge status="rejected" />;
  return (
    <div className="space-y-2">
      {showCode && <Input aria-label={t("community.joinCode")} placeholder={t("community.joinCode")} maxLength={32} value={code} onChange={(e) => setCode(e.target.value)} className="uppercase" />}
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" loading={join.isPending} onClick={() => join.mutate()}>{community.type === "open" ? t("community.joinNow") : t("community.join")}</Button>
        {community.type === "university" && !showCode && <button className="text-xs text-brand-800 underline" onClick={() => setShowCode(true)}>{t("community.haveCode")}</button>}
      </div>
    </div>
  );
}

export default function Communities() {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const [type, setType] = useState("");
  const [q, setQ] = useState("");
  const list = useQuery({ queryKey: ["communities", "list", type, q, user?.id], queryFn: () => api.communities.list({ type: type || undefined, q: q || undefined, limit: 100 }) });
  return (
    <>
      <PageHeader title={t("nav.communities")} subtitle={t("community.sub")} action={user && <Link to="/communities/new"><Button variant="secondary">{t("community.create")}</Button></Link>} />
      <div className="mb-6 grid gap-3 sm:grid-cols-3">
        <Input aria-label={t("common.search")} placeholder={t("community.searchPlaceholder")} value={q} onChange={(e) => setQ(e.target.value)} className="sm:col-span-2" />
        <Select aria-label={t("community.typeLabel")} value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">{t("community.allTypes")}</option>
          {(["area", "university", "open"] as const).map((x) => <option key={x} value={x}>{t(`community.type.${x}`)}</option>)}
        </Select>
      </div>
      {list.isLoading ? <Loading /> : list.isError ? <ErrorNotice message={errorMessage(list.error, t)} onRetry={() => list.refetch()} /> : !list.data?.length ? <EmptyState title={t("common.empty")} /> : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {list.data.map((c) => (
            <Card key={c.id} className="flex flex-col gap-3">
              <div>
                <Link to={`/communities/${c.id}`} className="text-lg font-semibold hover:underline">{c.name}</Link>
                <div className="mt-1.5 flex flex-wrap gap-2"><CommunityBadge name={t(`community.type.${c.type}`)} verified={c.verified} />{c.region && <Badge>{c.region}</Badge>}</div>
              </div>
              {c.description && <p className="line-clamp-3 text-sm text-slate-600">{c.description}</p>}
              <div className="mt-auto flex items-end justify-between gap-3 pt-2">
                <span className="text-sm text-slate-500">{t("community.members", { n: formatNumber(c.member_count, i18n.language) })}</span>
                <JoinControl community={c} />
              </div>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
