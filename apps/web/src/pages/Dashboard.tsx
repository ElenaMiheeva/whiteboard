import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Trash2, Users } from "lucide-react";
import { useBoards, useCreateBoard, useDeleteBoard } from "@/api/queries";
import { unwrapError } from "@/api/client";
import { ErrorState, LoadingState } from "@/components/ErrorState";
import type { BoardDTO } from "@/types";

export default function Dashboard(): JSX.Element {
  const boards = useBoards();
  const createBoard = useCreateBoard();
  const [newTitle, setNewTitle] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setCreateError(null);
    try {
      await createBoard.mutateAsync(newTitle.trim());
      setNewTitle("");
    } catch (err) {
      setCreateError(await unwrapError(err));
    }
  };

  return (
    <div className="mx-auto max-w-6xl p-6">
      <div className="mb-6 flex items-end justify-between gap-4">
        <h1 className="text-2xl font-semibold">Мои доски</h1>
        <form onSubmit={handleCreate} className="flex items-center gap-2">
          <input
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="Название новой доски"
            className="input w-64"
            maxLength={200}
          />
          <button type="submit" className="btn-primary" disabled={createBoard.isPending}>
            <Plus className="h-4 w-4" /> Создать
          </button>
        </form>
      </div>

      {createError && <div className="mb-4"><ErrorState message={createError} /></div>}

      {boards.isLoading && <LoadingState />}
      {boards.isError && <ErrorState message="Не удалось загрузить доски" />}

      {boards.data && boards.data.length === 0 && (
        <p className="text-muted">Нет досок. Создайте первую доску выше.</p>
      )}

      {boards.data && boards.data.length > 0 && (
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {boards.data.map((board) => (
            <BoardCard key={board.id} board={board} />
          ))}
        </ul>
      )}
    </div>
  );
}

function BoardCard({ board }: { board: BoardDTO }): JSX.Element {
  const remove = useDeleteBoard();
  const canManage = board.role === "OWNER";

  const handleDelete = async () => {
    if (!confirm(`Удалить доску «${board.title}»?`)) return;
    await remove.mutateAsync(board.id);
  };

  return (
    <li className="card flex flex-col justify-between gap-3">
      <div>
        <Link
          to={`/boards/${board.id}`}
          className="block text-lg font-medium text-fg hover:text-accent"
        >
          {board.title}
        </Link>
        <div className="mt-1 text-xs text-muted">
          Роль: <span className="font-mono">{board.role}</span>
          {" · "}обновлено {new Date(board.updated_at).toLocaleDateString()}
        </div>
      </div>
      <div className="flex items-center gap-2">
        <Link to={`/boards/${board.id}/settings`} className="btn-ghost">
          <Users className="h-4 w-4" /> Участники
        </Link>
        {canManage && (
          <button onClick={handleDelete} className="btn-ghost text-red-400 hover:text-red-300">
            <Trash2 className="h-4 w-4" />
          </button>
        )}
      </div>
    </li>
  );
}
