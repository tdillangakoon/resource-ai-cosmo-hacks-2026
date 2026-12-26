import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../components/Badges";
import { ImageIcon } from "../components/icons";
import { useToast } from "../components/Toast";
import { Button, Card, EmptyState, ErrorNotice, Field, Loading, Modal, PageHeader, Select, Stat, Tabs, Textarea } from "../components/ui";
import { errorMessage } from "../lib/errors";
import { formatRelative } from "../lib/format";

type Tab = "members" | "listings" | "reports" | "platform";

export default function Admin() {
  const { t, i18n } = useTranslation();
  const { isPlatformAdmin } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState<Tab>("listings");
  const [rejecting, setRejecting] = useState<string | null>(null);
  const [note, setNote] = useState("");

  const mine = useQuery({ queryKey: ["communities", "mine"], queryFn: api.communities.mine });
  const all = useQuery({ queryKey: ["communities", "all"], queryFn: () => api.communities.list({ limit: 100 }), enabled: isPlatformAdmin });
  const managed = isPlatformAdmin
    ? (all.data ?? []).map((c) => ({ id: c.id, name: c.name }))
    : (mine.data ?? []).filter((m) => m.role === "admin" && m.status === "approved").map((m) => ({ id: m.community_id, name: m.community_name }));
  const cid = params.get("community") && managed.some((m) => m.id === params.get("community")) ? params.get("community")! : (managed[0]?.id ?? "");

  const members = useQuery({ queryKey: ["admin", "members", cid], queryFn: () => api.communities.members(cid, "pending"), enabled: !!cid });
  const listings = useQuery({ queryKey: ["admin", "listings", cid], queryFn: () => api.communities.listings(cid, "pending"), enabled: !!cid });
  const reports = useQuery({ queryKey: ["admin", "reports"], queryFn: () => api.admin.reports("open") });
  const stats = useQuery({ queryKey: ["admin", "stats"], queryFn: api.admin.stats, enabled: isPlatformAdmin });
  const unverified = useQuery({ queryKey: ["communities", "unverified"], queryFn: () => api.communities.list({ verified: false, limit: 100 }), enabled: isPlatformAdmin });

  const done = (msg: string) => { toast.push("success", msg); void qc.invalidateQueries({ queryKey: ["admin"] }); void qc.invalidateQueries({ queryKey: ["communities"] }); void qc.invalidateQueries({ queryKey: ["listings"] }); };
  const onError = (e: unknown) => toast.push("error", errorMessage(e, t));
  const decideMember = useMutation({ mutationFn: (v: { uid: string; status: "approved" | "rejected" }) => api.communities.decideMember(cid, v.uid, { status: v.status }), onSuccess: () => done(t("admin.done")), onError });
  const decideListing = useMutation({ mutationFn: (v: { id: string; status: "approved" | "rejected"; note?: string }) => api.listings.decide(v.id, { status: v.status, note: v.note }), onSuccess: () => { done(t("admin.done")); setRejecting(null); setNote(""); }, onError });
  const decideReport = useMutation({ mutationFn: (v: { id: string; status: "dismissed" | "actioned" }) => api.admin.decideReport(v.id, { status: v.status }), onSuccess: () => done(t("admin.done")), onError });
  const verify = useMutation({ mutationFn: (id: string) => api.communities.verify(id, true), onSuccess: () => done(t("admin.verified")), onError });

  if (mine.isLoading) return <Loading />;
  const tabs: { id: Tab; label: string; badge?: number }[] = [
    { id: "listings", label: t("admin.pendingListings"), badge: listings.data?.length },
    { id: "members", label: t("admin.pendingMembers"), badge: members.data?.length },
    { id: "reports", label: t("admin.reports"), badge: reports.data?.length },
    ...(isPlatformAdmin ? [{ id: "platform" as Tab, label: t("admin.platform") }] : []),
  ];
  const Q = ({ q, children }: { q: { isLoading: boolean; isError: boolean; error: unknown; refetch: () => void }; children: React.ReactNode }) =>
    q.isLoading ? <Loading /> : q.isError ? <ErrorNotice message={errorMessage(q.error, t)} onRetry={() => q.refetch()} /> : <>{children}</>;

  return (
    <>
      <PageHeader title={t("nav.admin")} subtitle={t("admin.sub")} action={managed.length > 0 && tab !== "reports" && tab !== "platform" && (
        <Select aria-label={t("nav.communities")} value={cid} onChange={(e) => setParams({ community: e.target.value })} className="w-60">{managed.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Select>)} />
      <Tabs value={tab} onChange={setTab} tabs={tabs} />

      {tab === "listings" && <Q q={listings}>{!listings.data?.length ? <EmptyState title={t("admin.noListings")} /> : (
        <div className="space-y-3">{listings.data.map((l) => (
          <Card key={l.id} className="flex flex-wrap items-center gap-4 !p-3">
            <div className="h-16 w-16 shrink-0 overflow-hidden rounded-lg bg-slate-100">{l.image_url ? <img src={l.image_url} alt="" className="h-full w-full object-cover" /> : <div className="flex h-full items-center justify-center text-slate-300"><ImageIcon /></div>}</div>
            <div className="min-w-0 flex-1"><Link to={`/listings/${l.id}`} className="font-semibold hover:underline">{l.title}</Link><p className="text-sm text-slate-600">{t(`category.${l.category}`)} · {t(`condition.${l.condition}`)} · {t(`type.${l.listing_type}`)} · {formatRelative(l.created_at, i18n.language)}</p></div>
            <div className="flex gap-2">
              <Button size="sm" loading={decideListing.isPending && decideListing.variables?.id === l.id && decideListing.variables.status === "approved"} onClick={() => decideListing.mutate({ id: l.id, status: "approved" })}>{t("admin.approve")}</Button>
              <Button size="sm" variant="secondary" onClick={() => setRejecting(l.id)}>{t("admin.reject")}</Button>
            </div>
          </Card>))}</div>)}</Q>}

      {tab === "members" && <Q q={members}>{!members.data?.length ? <EmptyState title={t("admin.noMembers")} /> : (
        <div className="space-y-3">{members.data.map((m) => (
          <Card key={m.user_id} className="flex flex-wrap items-center justify-between gap-3 !p-4">
            <div><p className="font-semibold">{m.full_name}</p><p className="text-sm text-slate-600">{m.email} · {formatRelative(m.requested_at, i18n.language)}</p></div>
            <div className="flex gap-2"><Button size="sm" loading={decideMember.isPending && decideMember.variables?.uid === m.user_id && decideMember.variables.status === "approved"} onClick={() => decideMember.mutate({ uid: m.user_id, status: "approved" })}>{t("admin.approve")}</Button><Button size="sm" variant="secondary" onClick={() => decideMember.mutate({ uid: m.user_id, status: "rejected" })}>{t("admin.reject")}</Button></div>
          </Card>))}</div>)}</Q>}

      {tab === "reports" && <Q q={reports}>{!reports.data?.length ? <EmptyState title={t("admin.noReports")} /> : (
        <div className="space-y-3">{reports.data.map((r) => (
          <Card key={r.id} className="space-y-2">
            <div className="flex flex-wrap items-center gap-2"><Link to={`/listings/${r.listing_id}`} className="font-semibold hover:underline">{r.listing_title}</Link><StatusBadge status={r.listing_status} /><span className="text-sm text-slate-500">{r.community}</span></div>
            <p className="text-sm text-slate-700">“{r.reason}” <span className="text-slate-500">— {r.reporter}, {formatRelative(r.created_at, i18n.language)}</span></p>
            <div className="flex gap-2"><Button size="sm" variant="danger" loading={decideReport.isPending && decideReport.variables?.id === r.id && decideReport.variables.status === "actioned"} onClick={() => decideReport.mutate({ id: r.id, status: "actioned" })}>{t("admin.remove")}</Button><Button size="sm" variant="secondary" onClick={() => decideReport.mutate({ id: r.id, status: "dismissed" })}>{t("admin.dismiss")}</Button></div>
          </Card>))}</div>)}</Q>}

      {tab === "platform" && isPlatformAdmin && (
        <div className="space-y-6">
          <Q q={stats}>{stats.data && (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label={t("admin.users")} value={stats.data.users} />
              <Stat label={t("admin.openReports")} value={stats.data.open_reports} />
              <Stat label={t("admin.unverifiedCommunities")} value={stats.data.unverified_communities} />
              <Stat label={t("admin.liveListings")} value={stats.data.listings_by_status.approved ?? 0} />
            </div>)}</Q>
          <div><h2 className="mb-3 font-semibold">{t("admin.verifyTitle")}</h2>
            <Q q={unverified}>{!unverified.data?.length ? <EmptyState title={t("admin.allVerified")} /> : (
              <div className="space-y-3">{unverified.data.map((c) => <Card key={c.id} className="flex items-center justify-between gap-3 !p-4"><div><Link className="font-semibold hover:underline" to={`/communities/${c.id}`}>{c.name}</Link><p className="text-sm text-slate-600">{t(`community.type.${c.type}`)} · {t("community.members", { n: c.member_count })}</p></div><Button size="sm" loading={verify.isPending && verify.variables === c.id} onClick={() => verify.mutate(c.id)}>{t("admin.verify")}</Button></Card>)}</div>)}</Q></div>
          <Link to="/admin/learning" className="inline-block text-sm font-medium text-brand-800 underline">{t("learning.title")}</Link>
        </div>
      )}

      <Modal open={!!rejecting} onClose={() => setRejecting(null)} title={t("admin.reject")}>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (rejecting) decideListing.mutate({ id: rejecting, status: "rejected", note: note.trim() || undefined }); }}>
          <Field label={t("admin.note")}>{(id) => <Textarea id={id} rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setRejecting(null)}>{t("common.cancel")}</Button><Button type="submit" variant="danger" loading={decideListing.isPending}>{t("admin.reject")}</Button></div>
        </form>
      </Modal>
    </>
  );
}
