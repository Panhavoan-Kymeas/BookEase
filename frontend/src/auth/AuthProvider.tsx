import { useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";

import { authApi } from "../api/auth";
import { refreshAccessToken } from "../api/client";
import type { LoginRequest, RegisterRequest, User } from "../api/types";
import { usersApi } from "../api/users";
import { AuthContext, type AuthContextValue, type AuthStatus } from "./AuthContext";
import { tokenStore } from "./tokenStore";

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUserState] = useState<User | null>(null);

  const becomeAnonymous = useCallback(() => {
    tokenStore.set(null);
    setUserState(null);
    setStatus("anonymous");
    queryClient.clear();
  }, [queryClient]);

  // Restore the session from the refresh cookie on page load.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const token = await refreshAccessToken();
      if (!token) {
        if (!cancelled) setStatus("anonymous");
        return;
      }
      try {
        const me = await usersApi.me();
        if (!cancelled) {
          setUserState(me);
          setStatus("authenticated");
        }
      } catch {
        if (!cancelled) setStatus("anonymous");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    tokenStore.onSessionExpired(becomeAnonymous);
    return () => tokenStore.onSessionExpired(null);
  }, [becomeAnonymous]);

  const login = useCallback(async (data: LoginRequest) => {
    const tokens = await authApi.login(data);
    tokenStore.set(tokens.access_token);
    setUserState(await usersApi.me());
    setStatus("authenticated");
  }, []);

  const register = useCallback(
    async (data: RegisterRequest) => {
      await authApi.register(data);
      await login({ email: data.email, password: data.password });
    },
    [login],
  );

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      becomeAnonymous();
    }
  }, [becomeAnonymous]);

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, login, register, logout, setUser: setUserState }),
    [status, user, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
