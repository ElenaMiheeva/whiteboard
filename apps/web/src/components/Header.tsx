import { Link, useNavigate } from "react-router-dom";
import { LogOut, User as UserIcon } from "lucide-react";
import { useAuthStore } from "@/store/auth";
import { useLogout } from "@/api/queries";
import { ThemeToggle } from "./ThemeToggle";

export function Header(): JSX.Element {
  const user = useAuthStore((s) => s.user);
  const logout = useLogout();
  const navigate = useNavigate();

  return (
    <header className="border-b border-line bg-panel">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <Link to="/" className="text-lg font-semibold text-fg">
          Whiteboard
        </Link>
        <nav className="flex items-center gap-2">
          <ThemeToggle />
          {user ? (
            <>
              <span className="hidden text-sm text-muted md:inline">{user.display_name}</span>
              <Link to="/profile" className="btn-ghost" aria-label="Профиль">
                <UserIcon className="h-4 w-4" />
              </Link>
              <button
                className="btn-ghost"
                onClick={() => {
                  logout.mutate(undefined, { onSettled: () => navigate("/login") });
                }}
              >
                <LogOut className="h-4 w-4" />
                <span className="hidden md:inline">Выйти</span>
              </button>
            </>
          ) : (
            <>
              <Link to="/login" className="btn-ghost">Войти</Link>
              <Link to="/register" className="btn-primary">Регистрация</Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
