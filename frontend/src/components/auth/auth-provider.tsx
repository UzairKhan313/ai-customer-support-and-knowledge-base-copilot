"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { api, refreshAccessToken } from "@/lib/api";
import { onAccessTokenChange, setAccessToken } from "@/lib/auth-token";
import type { TokenResponse, User } from "@/types/api";

type AuthStatus = "loading" | "authenticated" | "unauthenticated";
type LoginCredentials = { email: string; password: string };

type AuthContextValue = {
  user: User | null;
  status: AuthStatus;
  login: (credentials: LoginCredentials) => Promise<User>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");

  // 1. App start / page reload: restore the session from the httpOnly refresh cookie
  useEffect(() => {
    let cancelled = false;

    async function restoreSession() {
      const token = await refreshAccessToken();
      if (!token) {
        if (!cancelled) setStatus("unauthenticated");
        return;
      }
      try {
        const me = await api.get<User>("/auth/me");
        if (!cancelled) {
          setUser(me);
          setStatus("authenticated");
        }
      } catch {
        if (!cancelled) setStatus("unauthenticated");
      }
    }

    restoreSession();
    return () => {
      cancelled = true;
    };
  }, []);

  // 2. Token cleared anywhere (logout, or refresh failed mid-session) → logged out
  useEffect(
    () =>
      onAccessTokenChange((token) => {
        if (token === null) {
          setUser(null);
          setStatus("unauthenticated");
        }
      }),
    [],
  );

  const login = useCallback(async ({ email, password }: LoginCredentials) => {
    const { access_token } = await api.post<TokenResponse>("/auth/login", { email, password });
    setAccessToken(access_token);
    const me = await api.get<User>("/auth/me");
    setUser(me);
    setStatus("authenticated");
    return me;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout"); // revokes the refresh token + clears the cookie
    } catch {
      // Even if the request fails, log out locally
    }
    setAccessToken(null); // → listener above sets user=null, status="unauthenticated"
    queryClient.clear(); // drop cached data from the previous user
  }, [queryClient]);

  const value = useMemo(
    () => ({ user, status, login, logout }),
    [user, status, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}
