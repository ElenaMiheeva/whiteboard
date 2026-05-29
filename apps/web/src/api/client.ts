import ky, { type KyInstance, HTTPError } from "ky";
import { useAuthStore } from "@/store/auth";
import type { ApiError, AuthResponse } from "@/types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const API_BASE = `${API_URL}/api/v1`;

let refreshInFlight: Promise<AuthResponse | null> | null = null;

async function refreshAccessToken(): Promise<AuthResponse | null> {
  const refresh = useAuthStore.getState().refresh_token;
  if (!refresh) return null;
  try {
    const data = await ky
      .post(`${API_BASE}/auth/refresh`, { json: { refresh_token: refresh } })
      .json<AuthResponse>();
    useAuthStore.getState().setSession(data);
    return data;
  } catch {
    useAuthStore.getState().clear();
    return null;
  }
}

export const api: KyInstance = ky.create({
  prefixUrl: API_BASE,
  retry: { limit: 0 },
  timeout: 15_000,
  hooks: {
    beforeRequest: [
      (request) => {
        const token = useAuthStore.getState().access_token;
        if (token) {
          request.headers.set("Authorization", `Bearer ${token}`);
        }
      },
    ],
    afterResponse: [
      async (request, _opts, response) => {
        if (response.status !== 401) return response;

        const url = request.url;
        if (url.includes("/auth/login") || url.includes("/auth/refresh")) {
          return response;
        }
        // одна попытка refresh, общая для всех параллельных 401-ответов
        refreshInFlight ??= refreshAccessToken();
        const refreshed = await refreshInFlight;
        refreshInFlight = null;
        if (!refreshed) return response;

        request.headers.set("Authorization", `Bearer ${refreshed.tokens.access_token}`);
        return ky(request);
      },
    ],
  },
});

export async function unwrapError(err: unknown): Promise<string> {
  if (err instanceof HTTPError) {
    try {
      const body = (await err.response.json()) as ApiError;
      return body.error?.message ?? err.message;
    } catch {
      return err.message;
    }
  }
  if (err instanceof Error) return err.message;
  return "Unknown error";
}
