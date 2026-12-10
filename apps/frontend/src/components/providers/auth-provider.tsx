"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { apiRequest, ApiError, createApiClient, type ApiClient } from "@/lib/api/client";
import {
  clearSession,
  getAccessToken,
  getRefreshToken,
  getStoredProfile,
  saveProfile,
  saveTokens,
} from "@/lib/api/session";
import type { MeResponse } from "@/lib/api/types";

type Status = "loading" | "authenticated" | "anonymous";

interface RegisterInput {
  email: string;
  password: string;
  full_name: string;
  organization_name: string;
  workspace_name: string;
}

interface AuthContextValue {
  status: Status;
  profile: MeResponse | null;
  error: string | null;
  api: ApiClient;
  login: (email: string, password: string) => Promise<void>;
  register: (input: RegisterInput) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  workspaceId: string | null;
  hasPermission: (permission: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [profile, setProfile] = useState<MeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const workspaceId = profile?.workspace?.id ?? null;

  // The client is rebuilt only when the active workspace changes, so requests
  // always carry the workspace the UI is showing.
  const api = useMemo(
    () => createApiClient(() => getAccessToken(), () => workspaceId),
    [workspaceId],
  );

  const loadProfile = useCallback(async () => {
    if (!getAccessToken()) {
      setStatus("anonymous");
      setProfile(null);
      return;
    }
    try {
      const me = await api.me();
      setProfile(me);
      saveProfile(me);
      setStatus("authenticated");
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        clearSession();
      }
      setProfile(null);
      setStatus("anonymous");
    }
  }, [api]);

  useEffect(() => {
    const cached = getStoredProfile();
    if (cached) {
      setProfile(cached);
      setStatus("authenticated");
    }
    void loadProfile();
  }, [loadProfile]);

  const login = useCallback(
    async (email: string, password: string) => {
      setError(null);
      const tokens = await api.login(email, password);
      saveTokens(tokens);
      await loadProfile();
    },
    [api, loadProfile],
  );

  const register = useCallback(
    async (input: RegisterInput) => {
      setError(null);
      const response = await api.register(input);
      saveTokens(response.tokens);
      await loadProfile();
    },
    [api, loadProfile],
  );

  const logout = useCallback(async () => {
    const refreshToken = getRefreshToken();
    const token = getAccessToken();
    try {
      if (token && refreshToken) {
        await apiRequest<void>("/auth/logout", {
          method: "POST",
          body: { refresh_token: refreshToken },
          token,
        });
      }
    } catch {
      // Local sign-out must succeed even when the API is unreachable.
    } finally {
      clearSession();
      setProfile(null);
      setStatus("anonymous");
    }
  }, []);

  const refreshProfile = useCallback(async () => {
    await loadProfile();
  }, [loadProfile]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      profile,
      error,
      api,
      login,
      register,
      logout,
      refreshProfile,
      workspaceId: profile?.workspace?.id ?? null,
      hasPermission: (permission: string) => profile?.permissions.includes(permission) ?? false,
    }),
    [status, profile, error, api, login, register, logout, refreshProfile],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
