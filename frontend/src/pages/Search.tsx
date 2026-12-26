import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { CATEGORIES, LISTING_TYPES } from "../api/types";
import { ListingCardView } from "../components/ListingCard";
import { SearchIcon } from "../components/icons";
import { Button, EmptyState, ErrorNotice, Input, Loading, Notice, PageHeader, Select } from "../components/ui";
import { errorMessage } from "../lib/errors";
import { useGeolocation } from "../lib/geo";

const RADII = [2, 5, 10, 25, 50, 100] as const;

export default function Search() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const geo = useGeolocation();
  const q = params.get("q") ?? "";
  const near = params.get("near") !== "0"; // near me is the default (spec section 4)
  const radius = params.get("radius") ?? "25";
  const category = params.get("category") ?? "";
  const type = params.get("type") ?? "";
  const urgent = params.get("urgent") === "1";
  const [draft, setDraft] = useState(q);
  useEffect(() => setDraft(q), [q]);

  const set = (k: string, v: string | null) => {
    const p = new URLSearchParams(params);
    if (v) p.set(k, v); else p.delete(k);
    setParams(p, { replace: true });
  };
  const located = near && geo.coords;
  const query = {
    q, category, type, urgent: urgent || undefined, limit: 24,
    ...(located ? { lat: geo.coords!.lat, lng: geo.coords!.lng, radius: Number(radius) } : {}),
  }; // prettier-ignore
  const res = useQuery({ queryKey: ["search", query], queryFn: ({ signal }) => api.search(query, signal) });

  function submit(e: FormEvent) {
    e.preventDefault();
    set("q", draft.trim() || null);
  }

  return (
    <>
      <PageHeader title={t("nav.search")} subtitle={t("search.sub")} />
      <form onSubmit={submit} className="mb-4 flex gap-2">
        <div className="relative flex-1">
          <SearchIcon className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <Input aria-label={t("nav.search")} value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={t("search.placeholder")} maxLength={200} className="h-12 pl-10 text-base" />
        </div>
        <Button type="submit" className="h-12 px-6">{t("nav.search")}</Button>
      </form>

      <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Select aria-label={t("search.nearMe")} value={near ? radius : "any"} onChange={(e) => {
          const v = e.target.value;
          const p = new URLSearchParams(params);
          if (v === "any") p.set("near", "0"); else { p.delete("near"); p.set("radius", v); }
          setParams(p, { replace: true });
        }}>
          {RADII.map((r) => <option key={r} value={r}>{t("search.within", { km: r })}</option>)}
          <option value="any">{t("search.anywhere")}</option>
        </Select>
        <Select aria-label={t("listing.category")} value={category} onChange={(e) => set("category", e.target.value || null)}>
          <option value="">{t("browse.allCategories")}</option>
          {CATEGORIES.map((c) => <option key={c} value={c}>{t(`category.${c}`)}</option>)}
        </Select>
        <Select aria-label={t("listing.type")} value={type} onChange={(e) => set("type", e.target.value || null)}>
          <option value="">{t("browse.allTypes")}</option>
          {LISTING_TYPES.map((c) => <option key={c} value={c}>{t(`type.${c}`)}</option>)}
        </Select>
        <label className="flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
          <input type="checkbox" checked={urgent} onChange={(e) => set("urgent", e.target.checked ? "1" : null)} />
          {t("search.urgent")}
        </label>
      </div>

      {near && !geo.coords && (
        <div className="mb-4">
          <Notice tone="blue">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span>{geo.status === "denied" ? t("search.locationDenied") : t("search.locationAsk")}</span>
              {geo.status !== "denied" && <Button size="sm" loading={geo.status === "asking"} onClick={geo.request}>{t("map.useMyLocation")}</Button>}
            </div>
          </Notice>
        </div>
      )}
      {res.data?.mode === "keyword" && <div className="mb-4"><Notice tone="amber">{t("search.keywordFallback")}</Notice></div>}

      {res.isLoading ? <Loading /> : res.isError ? <ErrorNotice message={errorMessage(res.error, t)} onRetry={() => res.refetch()} /> : res.data!.results.length === 0 ? (
        <EmptyState title={t("search.noResults")} />
      ) : (
        <>
          <p className="mb-3 text-sm text-slate-600">{t("search.count", { count: res.data!.results.length })}</p>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {res.data!.results.map((r) => (
              <ListingCardView
                key={r.listing_id}
                listing={{
                  id: r.listing_id,
                  title: r.title,
                  category: r.category,
                  condition: r.condition,
                  listing_type: r.listing_type,
                  price_label: r.price_label,
                  quantity_available: r.quantity_available,
                  area_name: r.area_name,
                  image_url: r.image_url,
                }}
                communityName={r.community}
                distanceKm={r.distance_km}
                reason={r.reason}
                decisionId={res.data!.decision_id}
              />
            ))}
          </div>
        </>
      )}
      {geo.coords && near && <p className="mt-6 text-xs text-slate-500">{t("search.locationNote")} <button className="underline" onClick={geo.clear}>{t("map.clear")}</button></p>}
    </>
  );
}
