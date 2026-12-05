import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, getToken, setToken } from "@/services/api";
import type { UserProfile } from "@/types/api";

/** API profile plus `name`, which the existing Header and Sidebar display. */
export type AuthUser = UserProfile & { name: string };

interface AuthContextValue {
  user: AuthUser | null;
  isAuthenticated: boolean;
  /** True while a stored token is being checked against /auth/me. */
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

// Left behind by the former simulated login; never trusted, only removed.
const LEGACY_USER_KEY = "sentinelx-user";

const AuthContext = createContext<AuthContextValue | null>(null);

const toAuthUser = (profile: UserProfile): AuthUser => ({ ...profile, name: profile.full_name });

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => getToken() !== null);

  useEffect(() => {
    try {
      localStorage.removeItem(LEGACY_USER_KEY);
    } catch {
      // Storage unavailable: nothing to clean up.
    }
    if (!getToken()) return;

    let cancelled = false;
    api
      .me()
      .then((profile) => {
        if (!cancelled) setUser(toAuthUser(profile));
      })
      .catch(() => {
        // Expired or invalid token: drop it and fall back to the login page.
        if (!cancelled) {
          setToken(null);
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.login(email, password);
    setToken(res.access_token);
    setUser(toAuthUser(res.user));
  }, []);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, isAuthenticated: user !== null, isLoading, login, logout }),
    [user, isLoading, login, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}