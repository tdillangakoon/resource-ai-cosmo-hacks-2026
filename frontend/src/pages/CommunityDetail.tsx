import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import { CommunityBadge } from "../components/Badges";
import { ListingCardView } from "../components/ListingCard";
import { Badge, Button, Card, EmptyState, ErrorNotice, Loading, Notice } from "../components/ui";
import { errorMessage } from "../lib/errors";
import { JoinControl } from "./Communities";

export default function CommunityDetail() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const c = useQuery({ queryKey: ["communities", id], queryFn: () => api.communities.get(id) });
  const items = useQuery({ queryKey: ["listings", "community", id], queryFn: () => api.listings.browse({ community_id: id, limit: 24 }) });
  if (c.isLoading) return <Loading />;
  if (c.isError || !c.data) return <ErrorNotice message={errorMessage(c.error, t)} onRetry={() => c.refetch()} />;
  const x = c.data;
  const isAdmin = x.my_role === "admin" && x.my_status === "approved";
  return (
    <div className="space-y-6">
      <Card className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold sm:text-3xl">{x.name}</h1>
            <div className="mt-2 flex flex-wrap gap-2"><CommunityBadge name={t(`community.type.${x.type}`)} verified={x.verified} />{x.region && <Badge>{x.region}</Badge>}<Badge>{t("community.members", { n: x.member_count })}</Badge></div>
          </div>
          <JoinControl community={x} />
        </div>
        {x.description && <p className="text-slate-700">{x.description}</p>}
        {!x.verified && <Notice tone="amber">{t("community.unverifiedNote")}</Notice>}
        {isAdmin && (
          <Notice tone="green">
            <p className="font-medium">{t("community.youAreAdmin")}</p>
            {x.join_code && <p className="mt-1">{t("community.joinCode")}: <code className="rounded bg-white px-2 py-0.5 font-mono text-base font-semibold">{x.join_code}</code></p>}
            <Link to={`/admin?community=${x.id}`}><Button size="sm" className="mt-3">{t("community.manage")}</Button></Link>
          </Notice>
        )}
      </Card>
      <section>
        <h2 className="mb-3 text-xl font-bold">{t("community.itemsHere")}</h2>
        {items.isLoading ? <Loading /> : !items.data?.length ? <EmptyState title={t("browse.empty")} /> : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{items.data.map((l) => <ListingCardView key={l.id} listing={l} />)}</div>
        )}
      </section>
    </div>
  );
}
