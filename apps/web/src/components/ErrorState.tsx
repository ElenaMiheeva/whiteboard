import { AlertTriangle } from "lucide-react";

export function ErrorState({ message }: { message: string }): JSX.Element {
  return (
    <div className="flex items-start gap-2 rounded-md border border-red-700/50 bg-red-900/20 p-3 text-sm text-red-300">
      <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function LoadingState(): JSX.Element {
  return <div className="text-sm text-muted">Загрузка...</div>;
}
