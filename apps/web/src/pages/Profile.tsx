import { useAuthStore } from "@/store/auth";

export default function Profile(): JSX.Element {
  const user = useAuthStore((s) => s.user);
  if (!user) return <div className="p-6">Не авторизован</div>;
  return (
    <div className="mx-auto max-w-md p-6">
      <h1 className="mb-4 text-2xl font-semibold">Профиль</h1>
      <div className="card space-y-2 text-sm">
        <div>
          <span className="text-muted">Имя: </span>
          {user.display_name}
        </div>
        <div>
          <span className="text-muted">Email: </span>
          {user.email}
        </div>
        <div>
          <span className="text-muted">ID: </span>
          <code className="text-xs">{user.id}</code>
        </div>
      </div>
    </div>
  );
}
