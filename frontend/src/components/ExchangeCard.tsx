import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Exchange } from "../api/types";
import { errorMessage } from "../lib/errors";
import { formatRelative } from "../lib/format";
import { StatusBadge } from "./Badges";
import { ImageIcon } from "./icons";
import { useToast } from "./Toast";
import { Button, Card, Field, Notice, Textarea } from "./ui";

function Stars({ value, onChange }: { value: number; onChange: (n: number) => void }) {
  const { t } = useTranslation();
  return (
    <div className="flex gap-1" role="radiogroup" aria-label={t("exchange.feedback")}>
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={value === n}
          aria-label={`${n}`}
          onClick={() => onChange(n)}
          className={`h-9 w-9 rounded-md border text-lg ${n <= value ? "border-amber-400 bg-amber-100 text-amber-600" : "border-slate-300 bg-white text-slate-300"}`}
        >
          ★
        </button>
      ))}
    </div>
  );
}

function FeedbackForm({ exchange }: { exchange: Exchange }) {
  const { t } = useTranslation();
  const toast = useToast();
  const qc = useQueryClient();
  const [stars, setStars] = useState(0);
  const [bought, setBought] = useState<boolean | null>(null);
  const [comment, setComment] = useState("");
  const send = useMutation({
    mutationFn: () => api.exchanges.feedback(exchange.id, { usefulness: stars, would_have_bought: bought, comment: comment || undefined }),
    onSuccess: () => {
      toast.push("success", t("exchange.feedbackThanks"));
      void qc.invalidateQueries({ queryKey: ["exchanges"] });
    },
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  return (
    <form
      className="mt-3 space-y-3 rounded-lg bg-slate-50 p-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (stars) send.mutate();
      }}
    >
      <p className="text-sm font-medium">{t("exchange.feedback")}</p>
      <Stars value={stars} onChange={setStars} />
      <fieldset>
        <legend className="mb-1 text-sm">{t("exchange.wouldHaveBought")}</legend>
        <div className="flex gap-4 text-sm">
          {[true, false].map((v) => (
            <label key={String(v)} className="inline-flex items-center gap-2">
              <input type="radio" name={`bought-${exchange.id}`} checked={bought === v} onChange={() => setBought(v)} />
              {v ? t("common.yes") : t("common.no")}
            </label>
          ))}
        </div>
      </fieldset>
      <Field label={t("exchange.comment")}>{(id) => <Textarea id={id} rows={2} maxLength={500} value={comment} onChange={(e) => setComment(e.target.value)} />}</Field>
      <Button type="submit" size="sm" disabled={!stars} loading={send.isPending}>
        {t("common.submit")}
      </Button>
    </form>
  );
}

/** One exchange, with exactly the actions that are valid for this person in this state. */
export function ExchangeCard({ exchange: x }: { exchange: Exchange }) {
  const { t, i18n } = useTranslation();
  const toast = useToast();
  const qc = useQueryClient();
  const isOwner = x.my_role === "owner";
  const act = useMutation({
    mutationFn: (verb: "accept" | "reject" | "cancel" | "complete") => api.exchanges[verb](x.id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["exchanges"] });
      void qc.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  const other = isOwner ? x.requester : x.owner;
  const iConfirmed = isOwner ? x.owner_confirmed : x.requester_confirmed;
  const theyConfirmed = isOwner ? x.requester_confirmed : x.owner_confirmed;

  return (
    <Card className="space-y-3">
      <div className="flex gap-4">
        <div className="h-20 w-20 shrink-0 overflow-hidden rounded-lg bg-slate-100">
          {x.listing.image_url ? <img src={x.listing.image_url} alt="" className="h-full w-full object-cover" /> : <div className="flex h-full items-center justify-center text-slate-300"><ImageIcon /></div>}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Link to={`/listings/${x.listing.id}`} className="font-semibold text-slate-900 hover:underline">
              {x.listing.title}
            </Link>
            <StatusBadge status={x.status} />
          </div>
          <p className="mt-1 text-sm text-slate-600">
            {isOwner ? t("exchange.from", { name: other.name }) : t("exchange.to", { name: other.name })} · ×{x.quantity} · {formatRelative(x.created_at, i18n.language)}
          </p>
          {x.message && <p className="mt-2 rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-700">“{x.message}”</p>}
        </div>
      </div>

      {x.status === "accepted" && x.contact && (
        <Notice tone="green">
          <p className="font-medium">{t("exchange.contact")}</p>
          <p>{x.contact.name}</p>
          {x.contact.phone && <p><a className="underline" href={`tel:${x.contact.phone}`}>{x.contact.phone}</a></p>}
          <p><a className="underline" href={`mailto:${x.contact.email}`}>{x.contact.email}</a></p>
          <p className="mt-1 text-xs opacity-80">{t("exchange.arrange")}</p>
        </Notice>
      )}
      {x.status === "pending" && !isOwner && <p className="text-sm text-slate-600">{t("exchange.contactLocked")}</p>}

      <div className="flex flex-wrap gap-2">
        {x.status === "pending" && isOwner && (
          <>
            <Button size="sm" loading={act.isPending && act.variables === "accept"} onClick={() => act.mutate("accept")}>{t("exchange.accept")}</Button>
            <Button size="sm" variant="secondary" loading={act.isPending && act.variables === "reject"} onClick={() => act.mutate("reject")}>{t("exchange.reject")}</Button>
          </>
        )}
        {x.status === "pending" && !isOwner && (
          <Button size="sm" variant="secondary" loading={act.isPending} onClick={() => act.mutate("cancel")}>{t("exchange.cancel")}</Button>
        )}
        {x.status === "accepted" && (
          <>
            {!iConfirmed ? (
              <Button size="sm" loading={act.isPending && act.variables === "complete"} onClick={() => act.mutate("complete")}>{t("exchange.complete")}</Button>
            ) : (
              <span className="self-center text-sm text-slate-600">{theyConfirmed ? "" : t("exchange.waitingOther")}</span>
            )}
            <Button size="sm" variant="secondary" loading={act.isPending && act.variables === "cancel"} onClick={() => act.mutate("cancel")}>{t("exchange.cancel")}</Button>
          </>
        )}
      </div>

      {x.status === "completed" && !isOwner && !x.feedback_given && <FeedbackForm exchange={x} />}
      {x.status === "completed" && !isOwner && x.feedback_given && <p className="text-sm text-emerald-700">{t("exchange.feedbackThanks")}</p>}
    </Card>
  );
}
