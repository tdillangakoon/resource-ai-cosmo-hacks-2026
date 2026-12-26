import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { BellIcon, CloseIcon, MenuIcon, RecycleIcon } from "./icons";
import { LanguageSwitcher } from "./LanguageSwitcher";
import { Button, cx } from "./ui";

function UserMenu({ name, email, onLogout }: { name: string; email: string; onLogout: () => void }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const loc = useLocation();
  useEffect(() => setOpen(false), [loc.pathname]);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, []);
  const item = "block w-full px-4 py-2 text-left text-sm text-slate-700 hover:bg-slate-50";
  return (
    <div ref={ref} className="relative hidden md:block">
      <button className="flex items-center gap-1 rounded-md px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-100" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} title={email}>
        {name} <span aria-hidden="true" className="text-xs text-slate-500">▾</span>
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-40 mt-2 w-52 overflow-hidden rounded-lg border border-slate-200 bg-white py-1 shadow-lg">
          <Link role="menuitem" to="/my-items" className={item}>{t("nav.myItems")}</Link>
          <Link role="menuitem" to="/requests" className={item}>{t("nav.requests")}</Link>
          <Link role="menuitem" to="/profile" className={item}>{t("nav.profile")}</Link>
          <button role="menuitem" className={`${item} border-t border-slate-100`} onClick={onLogout}>{t("nav.logout")}</button>
        </div>
      )}
    </div>
  );
}

function NotificationBell() {
  const { t } = useTranslation();
  const { data } = useQuery({ queryKey: ["notifications", "unread"], queryFn: api.notifications.unreadCount, refetchInterval: 30_000 });
  const n = data?.unread ?? 0;
  return (
    <Link to="/notifications" aria-label={`${t("nav.notifications")}${n ? ` (${n})` : ""}`} className="relative rounded-md p-2 text-slate-700 hover:bg-slate-100">
      <BellIcon />
      {n > 0 && <span className="absolute -right-0.5 -top-0.5 min-w-5 rounded-full bg-red-600 px-1 text-center text-[11px] font-semibold leading-5 text-white">{n > 99 ? "99+" : n}</span>}
    </Link>
  );
}

export function Layout() {
  const { t, i18n } = useTranslation();
  const { user, logout, isPlatformAdmin } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [open, setOpen] = useState(false);
  const mine = useQuery({ queryKey: ["communities", "mine"], queryFn: api.communities.mine, enabled: !!user });
  const isCommunityAdmin = !!mine.data?.some((m) => m.role === "admin" && m.status === "approved");

  useEffect(() => setOpen(false), [loc.pathname]);
  useEffect(() => {
    document.documentElement.lang = i18n.resolvedLanguage ?? "en";
  }, [i18n.resolvedLanguage]);

  const links: { to: string; label: string; show: boolean }[] = [
    { to: "/browse", label: t("nav.browse"), show: true },
    { to: "/search", label: t("nav.search"), show: true },
    { to: "/communities", label: t("nav.communities"), show: true },
    { to: "/wanted", label: t("nav.wanted"), show: !!user },
    { to: "/impact", label: t("nav.impact"), show: true },
    { to: "/admin", label: t("nav.admin"), show: isCommunityAdmin || isPlatformAdmin },
  ];
  const mobileOnly: { to: string; label: string }[] = user
    ? [{ to: "/my-items", label: t("nav.myItems") }, { to: "/requests", label: t("nav.requests") }]
    : [];
  const linkCls = ({ isActive }: { isActive: boolean }) =>
    cx("whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium", isActive ? "bg-brand-50 text-brand-800" : "text-slate-700 hover:bg-slate-100");

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">
        {t("common.skip")}
      </a>
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-2.5">
          <Link to="/" className="mr-2 flex items-center gap-2 text-lg font-bold text-brand-800">
            <RecycleIcon width={26} height={26} className="text-brand-700" />
            <span>RE:SOURCE</span>
          </Link>
          <nav className="hidden flex-1 items-center gap-1 lg:flex" aria-label="Main">
            {links.filter((l) => l.show).map((l) => (
              <NavLink key={l.to} to={l.to} className={linkCls}>{l.label}</NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <LanguageSwitcher />
            {user ? (
              <>
                <NotificationBell />
                <Button size="sm" className="hidden sm:inline-flex" onClick={() => nav("/listings/new")}>{t("nav.postItem")}</Button>
                <UserMenu name={user.full_name.split(" ")[0]} email={user.email} onLogout={() => { logout(); nav("/"); }} />
              </>
            ) : (
              <>
                <Link to="/login" className="hidden px-2 text-sm font-medium text-slate-700 sm:block">{t("nav.login")}</Link>
                <Button size="sm" onClick={() => nav("/register")}>{t("nav.register")}</Button>
              </>
            )}
            <button className="rounded-md p-2 text-slate-700 hover:bg-slate-100 lg:hidden" aria-label="Menu" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
              {open ? <CloseIcon /> : <MenuIcon />}
            </button>
          </div>
        </div>
        {open && (
          <nav className="border-t border-slate-200 bg-white px-4 py-3 lg:hidden" aria-label="Mobile">
            <div className="flex flex-col gap-1">
              {links.filter((l) => l.show).map((l) => (
                <NavLink key={l.to} to={l.to} className={linkCls}>{l.label}</NavLink>
              ))}
              {mobileOnly.map((l) => <NavLink key={l.to} to={l.to} className={linkCls}>{l.label}</NavLink>)}
              {user ? (
                <>
                  <NavLink to="/listings/new" className={linkCls}>{t("nav.postItem")}</NavLink>
                  <NavLink to="/profile" className={linkCls}>{t("nav.profile")}</NavLink>
                  <button className="rounded-md px-3 py-2 text-left text-sm font-medium text-slate-700 hover:bg-slate-100" onClick={() => { logout(); nav("/"); }}>{t("nav.logout")}</button>
                </>
              ) : (
                <NavLink to="/login" className={linkCls}>{t("nav.login")}</NavLink>
              )}
            </div>
          </nav>
        )}
      </header>
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>
      <footer className="border-t border-slate-200 bg-white py-6 text-center text-xs text-slate-500">
        <p>{t("app.tagline")}</p>
        <p className="mt-1">{t("app.prototype")}</p>
      </footer>
    </div>
  );
}
