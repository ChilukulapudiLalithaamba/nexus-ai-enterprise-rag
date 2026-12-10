/** Token storage for the browser. Access tokens stay in localStorage for the
 *  session; a production app on a hostile network should prefer an httpOnly
 *  cookie exchange handled by a server route. */

import type { MeResponse, TokenPair } from "./types";

const ACCESS_KEY = "nexus.access_token";
const REFRESH_KEY = "nexus.refresh_token";
const PROFILE_KEY = "nexus.profile";

function safeLocalStorage(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function saveTokens(tokens: TokenPair): void {
  const storage = safeLocalStorage();
  storage?.setItem(ACCESS_KEY, tokens.access_token);
  storage?.setItem(REFRESH_KEY, tokens.refresh_token);
}

export function getAccessToken(): string | null {
  return safeLocalStorage()?.getItem(ACCESS_KEY) ?? null;
}

export function getRefreshToken(): string | null {
  return safeLocalStorage()?.getItem(REFRESH_KEY) ?? null;
}

export function saveProfile(profile: MeResponse): void {
  safeLocalStorage()?.setItem(PROFILE_KEY, JSON.stringify(profile));
}

export function getStoredProfile(): MeResponse | null {
  const raw = safeLocalStorage()?.getItem(PROFILE_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as MeResponse;
  } catch {
    return null;
  }
}

export function clearSession(): void {
  const storage = safeLocalStorage();
  storage?.removeItem(ACCESS_KEY);
  storage?.removeItem(REFRESH_KEY);
  storage?.removeItem(PROFILE_KEY);
}
