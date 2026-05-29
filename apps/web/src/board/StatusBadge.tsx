import type { ConnStatus } from "./useBoardSync";

const LABELS: Record<ConnStatus, { text: string; cls: string }> = {
  connecting: { text: "Подключение…", cls: "bg-amber-500/20 text-amber-300" },
  connected: { text: "Онлайн", cls: "bg-emerald-500/20 text-emerald-300" },
  reconnecting: { text: "Переподключение…", cls: "bg-amber-500/20 text-amber-300" },
  closed: { text: "Не в сети", cls: "bg-red-500/20 text-red-300" },
};

export function StatusBadge({ status }: { status: ConnStatus }): JSX.Element {
  const meta = LABELS[status];
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${meta.cls}`}>
      {meta.text}
    </span>
  );
}
