import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { AuthResponse, UserDTO } from "@/types";

interface AuthState {
  user: UserDTO | null;
  access_token: string | null;
  refresh_token: string | null;
  setSession: (resp: AuthResponse) => void;
  clear: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      access_token: null,
      refresh_token: null,
      setSession: (resp) =>
        set({
          user: resp.user,
          access_token: resp.tokens.access_token,
          refresh_token: resp.tokens.refresh_token,
        }),
      clear: () => set({ user: null, access_token: null, refresh_token: null }),
    }),
    { name: "wb.auth" },
  ),
);

export const isAuthenticated = (): boolean => Boolean(useAuthStore.getState().access_token);
