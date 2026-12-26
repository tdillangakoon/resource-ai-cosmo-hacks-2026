import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { ListingCardView } from "../components/ListingCard";
import { SearchIcon } from "../components/icons";
import { Button, Card, ErrorNotice, Input, Loading } from "../components/ui";
import { formatNumber } from "../lib/format";
import { errorMessage } from "../lib/errors";

export default function Home() {
  const { t, i18n } = useTranslation();
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const impact = useQuery({ queryKey: ["impact"], queryFn: () => api.impact() });
  const latest = useQuery({ queryKey: ["listings", "latest"], queryFn: () => api.listings.browse({ limit: 8 }) });
  const steps = [1, 2, 3, 4] as const;

  return (
    <div className="space-y-14">
      <section className="rounded-2xl bg-gradient-to-br from-brand-800 to-brand-600 px-6 py-12 text-white sm:px-12 sm:py-16">
        <h1 className="max-w-3xl text-3xl font-bold leading-tight sm:text-5xl">{t("home.heroTitle")}</h1>
        <p className="mt-4 max-w-2xl text-base text-brand-50 sm:text-lg">{t("home.heroSub")}</p>
        <form
          className="mt-8 flex max-w-2xl gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            nav(`/search?q=${encodeURIComponent(q)}`);
          }}
        >
          <div className="relative flex-1">
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <Input aria-label={t("nav.search")} value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search.placeholder")} className="h-12 pl-10 text-base text-slate-900" />
          </div>
          <Button type="submit" variant="light" className="h-12 px-6">{t("nav.search")}</Button>
        </form>
        <div className="mt-6 flex flex-wrap gap-3">
          <Button variant="light" onClick={() => nav("/listings/new")}>{t("nav.postItem")}</Button>
          <Button variant="ghostLight" onClick={() => nav("/communities")}>{t("home.findCommunity")}</Button>
        </div>
      </section>

      <section aria-labelledby="impact-h">
        <div className="mb-4 flex items-end justify-between">
          <h2 id="impact-h" className="text-xl font-bold">{t("impact.title")}</h2>
          <Link to="/impact" className="text-sm font-medium text-brand-800 hover:underline">{t("home.seeAll")}</Link>
        </div>
        {impact.isLoading ? <Loading /> : impact.data ? (
          <div className="grid gap-4 sm:grid-cols-3">
            <Card><p className="text-sm text-slate-600">{t("impact.itemsReused")}</p><p className="mt-1 text-3xl font-bold text-brand-800">{formatNumber(impact.data.items_reused, i18n.language)}</p></Card>
            <Card><p className="text-sm text-slate-600">{t("impact.activeListings")}</p><p className="mt-1 text-3xl font-bold text-brand-800">{formatNumber(impact.data.active_listings, i18n.language)}</p></Card>
            <Card><p className="text-sm text-slate-600">{t("impact.members")}</p><p className="mt-1 text-3xl font-bold text-brand-800">{formatNumber(impact.data.members, i18n.language)}</p></Card>
          </div>
        ) : <ErrorNotice message={errorMessage(impact.error, t)} onRetry={() => impact.refetch()} />}
      </section>

      <section aria-labelledby="how-h">
        <h2 id="how-h" className="mb-4 text-xl font-bold">{t("home.howTitle")}</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {steps.map((n) => (
            <Card key={n}>
              <span className="mb-3 flex h-8 w-8 items-center justify-center rounded-full bg-brand-100 text-sm font-bold text-brand-800">{n}</span>
              <h3 className="font-semibold">{t(`home.step${n}Title`)}</h3>
              <p className="mt-1 text-sm text-slate-600">{t(`home.step${n}Body`)}</p>
            </Card>
          ))}
        </div>
      </section>

      <section aria-labelledby="latest-h">
        <div className="mb-4 flex items-end justify-between">
          <h2 id="latest-h" className="text-xl font-bold">{t("home.latest")}</h2>
          <Link to="/browse" className="text-sm font-medium text-brand-800 hover:underline">{t("home.seeAll")}</Link>
        </div>
        {latest.isLoading ? <Loading /> : latest.data?.length ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {latest.data.map((l) => <ListingCardView key={l.id} listing={l} />)}
          </div>
        ) : latest.isError ? <ErrorNotice message={errorMessage(latest.error, t)} onRetry={() => latest.refetch()} /> : <p className="text-slate-600">{t("common.empty")}</p>}
      </section>
    </div>
  );
}
