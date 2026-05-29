import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import { useAuthStore } from "@/store/auth";
import type {
  AuthResponse,
  BoardDTO,
  BoardRole,
  InviteDTO,
  MemberDTO,
  UserDTO,
} from "@/types";

// --- auth ---

export function useLogin() {
  const setSession = useAuthStore((s) => s.setSession);
  return useMutation({
    mutationFn: async (input: { email: string; password: string }) =>
      api.post("auth/login", { json: input }).json<AuthResponse>(),
    onSuccess: (data) => setSession(data),
  });
}

export function useRegister() {
  const setSession = useAuthStore((s) => s.setSession);
  return useMutation({
    mutationFn: async (input: { email: string; password: string; display_name: string }) =>
      api.post("auth/register", { json: input }).json<AuthResponse>(),
    onSuccess: (data) => setSession(data),
  });
}

export function useLogout() {
  const clear = useAuthStore((s) => s.clear);
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => api.post("auth/logout"),
    onSuccess: () => {
      clear();
      qc.clear();
    },
  });
}

export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: async () => api.get("auth/me").json<UserDTO>(),
    enabled: Boolean(useAuthStore.getState().access_token),
  });
}

// --- boards ---

export function useBoards() {
  return useQuery({
    queryKey: ["boards"],
    queryFn: async () => api.get("boards").json<BoardDTO[]>(),
  });
}

export function useBoard(id: string | undefined) {
  return useQuery({
    queryKey: ["board", id],
    enabled: Boolean(id),
    queryFn: async () => api.get(`boards/${id}`).json<BoardDTO>(),
  });
}

export function useCreateBoard() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (title: string) =>
      api.post("boards", { json: { title } }).json<BoardDTO>(),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["boards"] }),
  });
}

export function useRenameBoard() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, title }: { id: string; title: string }) =>
      api.patch(`boards/${id}`, { json: { title } }).json<BoardDTO>(),
    onSuccess: (_d, vars) => {
      qc.invalidateQueries({ queryKey: ["boards"] });
      qc.invalidateQueries({ queryKey: ["board", vars.id] });
    },
  });
}

export function useDeleteBoard() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => api.delete(`boards/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["boards"] }),
  });
}

// --- members & invites ---

export function useMembers(boardId: string | undefined) {
  return useQuery({
    queryKey: ["members", boardId],
    enabled: Boolean(boardId),
    queryFn: async () => api.get(`boards/${boardId}/members`).json<MemberDTO[]>(),
  });
}

export function useChangeRole(boardId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ userId, role }: { userId: string; role: BoardRole }) =>
      api.patch(`boards/${boardId}/members/${userId}`, { json: { role } }).json<MemberDTO>(),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["members", boardId] }),
  });
}

export function useRemoveMember(boardId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (userId: string) =>
      api.delete(`boards/${boardId}/members/${userId}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["members", boardId] }),
  });
}

export function useCreateInvite(boardId: string) {
  return useMutation({
    mutationFn: async (input: { role: BoardRole; email?: string; ttl_hours?: number }) =>
      api.post(`boards/${boardId}/invites`, { json: input }).json<InviteDTO>(),
  });
}

export function useAcceptInvite() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (token: string) =>
      api.post("boards/invites/accept", { json: { token } }).json<BoardDTO>(),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["boards"] }),
  });
}
