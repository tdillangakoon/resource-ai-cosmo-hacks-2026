import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, tokenStore } from "../api/client";
import type { Lang, Profile } from "../api/types";
import i18n from "../i18n";

interface AuthValue {
  user: Profile | null;
  loading: boolean; // true while restoring a saved session on first load
  isPlatformAdmin: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (b: { email: string; password: string; full_name: string; phone?: string }) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const Ctx = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [user, setUser] = useState<Profile | null>(null);
  const [loading, setLoading] = useState<boolean>(() => tokenStore.get() !== null);

  const adopt = useCallback((p: Profile) => {
    setUser(p);
    if (p.preferred_language && p.preferred_language !== i18n.language) {
      localStorage.setItem("lang", p.preferred_language);
      void i18n.changeLanguage(p.preferred_language as Lang);
    }
  }, []);

  useEffect(() => {
    if (!tokenStore.get()) return;
    api.auth
      .me()
      .then(adopt)
      .catch(() => tokenStore.clear())
      .finally(() => setLoading(false));
  }, [adopt]);

  const logout = useCallback(() => {
    tokenStore.clear();
    setUser(null);
    qc.clear(); // never leave one person's cached data around for the next
  }, [qc]);

  useEffect(() => {
    window.addEventListener("auth:expired", logout);
    return () => window.removeEventListener("auth:expired", logout);
  }, [logout]);

  const value = useMemo<AuthValue>(
    () => ({
      user,
      loading,
      isPlatformAdmin: user?.role === "platform_admin",
      login: async (email, password) => {
        const t = await api.auth.login({ email, password });
        tokenStore.set({ access: t.access_token, refresh: t.refresh_token });
        adopt(await api.auth.me());
      },
      register: async (b) => {
        const t = await api.auth.register({ ...b, preferred_language: i18n.language });
        tokenStore.set({ access: t.access_token, refresh: t.refresh_token });
        adopt(await api.auth.me());
      },
      logout,
      refreshUser: async () => adopt(await api.auth.me()),
    }),
    [user, loading, adopt, logout],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth must be used inside <AuthProvider>");
  return v;
}
