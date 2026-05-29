import { useState } from "react";
import { useParams } from "react-router-dom";
import { Copy, UserMinus } from "lucide-react";
import {
  useBoard,
  useChangeRole,
  useCreateInvite,
  useMembers,
  useRemoveMember,
  useRenameBoard,
} from "@/api/queries";
import { unwrapError } from "@/api/client";
import { ErrorState, LoadingState } from "@/components/ErrorState";
import type { BoardRole } from "@/types";

const ROLES: BoardRole[] = ["OWNER", "EDITOR", "VIEWER"];

export default function BoardSettings(): JSX.Element {
  const { id = "" } = useParams<{ id: string }>();
  const board = useBoard(id);
  const members = useMembers(id);
  const rename = useRenameBoard();
  const changeRole = useChangeRole(id);
  const removeMember = useRemoveMember(id);
  const createInvite = useCreateInvite(id);

  const [title, setTitle] = useState("");
  const [inviteRole, setInviteRole] = useState<BoardRole>("EDITOR");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteUrl, setInviteUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (board.isLoading || members.isLoading) return <LoadingState />;
  if (board.isError || !board.data) return <ErrorState message="Доска не найдена" />;

  const canManage = board.data.role === "OWNER";
  const currentTitle = title || board.data.title;

  const submitRename = async () => {
    if (!title || title === board.data?.title) return;
    setError(null);
    try {
      await rename.mutateAsync({ id, title });
      setTitle("");
    } catch (e) {
      setError(await unwrapError(e));
    }
  };

  const submitInvite = async () => {
    setError(null);
    setInviteUrl(null);
    try {
      const inv = await createInvite.mutateAsync({
        role: inviteRole,
        email: inviteEmail.trim() || undefined,
        ttl_hours: 72,
      });
      setInviteUrl(inv.invite_url);
    } catch (e) {
      setError(await unwrapError(e));
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-6">
      <h1 className="text-2xl font-semibold">Настройки доски</h1>

      <section className="card space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-muted">
          Основное
        </h2>
        <div>
          <label className="label" htmlFor="title">Название</label>
          <div className="flex gap-2">
            <input
              id="title"
              value={currentTitle}
              onChange={(e) => setTitle(e.target.value)}
              disabled={!canManage}
              className="input"
              maxLength={200}
            />
            <button
              onClick={submitRename}
              disabled={!canManage || !title || title === board.data.title}
              className="btn-primary whitespace-nowrap"
            >
              Сохранить
            </button>
          </div>
        </div>
      </section>

      <section className="card space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-muted">
          Участники ({members.data?.length ?? 0})
        </h2>
        <ul className="divide-y divide-line">
          {members.data?.map((m) => (
            <li key={m.user_id} className="flex items-center justify-between py-2">
              <div>
                <div className="font-medium">{m.display_name}</div>
                <div className="text-xs text-muted">{m.email}</div>
              </div>
              <div className="flex items-center gap-2">
                <select
                  className="input w-32"
                  value={m.role}
                  disabled={!canManage}
                  onChange={async (e) => {
                    setError(null);
                    try {
                      await changeRole.mutateAsync({
                        userId: m.user_id,
                        role: e.target.value as BoardRole,
                      });
                    } catch (err) {
                      setError(await unwrapError(err));
                    }
                  }}
                >
                  {ROLES.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
                {canManage && m.user_id !== board.data?.owner_id && (
                  <button
                    className="btn-ghost text-red-400 hover:text-red-300"
                    onClick={async () => {
                      if (!confirm(`Убрать ${m.display_name}?`)) return;
                      setError(null);
                      try {
                        await removeMember.mutateAsync(m.user_id);
                      } catch (e) {
                        setError(await unwrapError(e));
                      }
                    }}
                  >
                    <UserMinus className="h-4 w-4" />
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>

      {canManage && (
        <section className="card space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-muted">
            Пригласить
          </h2>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
            <select
              className="input"
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value as BoardRole)}
            >
              <option value="EDITOR">EDITOR</option>
              <option value="VIEWER">VIEWER</option>
            </select>
            <input
              className="input md:col-span-2"
              placeholder="Email (опционально — открытая ссылка если пусто)"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
            />
          </div>
          <button onClick={submitInvite} className="btn-primary w-full">
            Создать ссылку
          </button>
          {inviteUrl && (
            <div className="flex items-center gap-2 rounded-md bg-bg p-2 text-xs">
              <code className="flex-1 break-all">{inviteUrl}</code>
              <button
                className="btn-ghost"
                onClick={() => navigator.clipboard.writeText(inviteUrl)}
                aria-label="Скопировать"
              >
                <Copy className="h-3 w-3" />
              </button>
            </div>
          )}
        </section>
      )}

      {error && <ErrorState message={error} />}
    </div>
  );
}
