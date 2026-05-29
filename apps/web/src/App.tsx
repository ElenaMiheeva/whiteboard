import { Suspense, lazy } from "react";
import { Route, Routes } from "react-router-dom";
import { Header } from "@/components/Header";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { LoadingState } from "@/components/ErrorState";

const Dashboard = lazy(() => import("@/pages/Dashboard"));
const Login = lazy(() => import("@/pages/Login"));
const Register = lazy(() => import("@/pages/Register"));
const Profile = lazy(() => import("@/pages/Profile"));
const BoardPage = lazy(() => import("@/pages/Board"));
const BoardSettings = lazy(() => import("@/pages/BoardSettings"));
const InviteAccept = lazy(() => import("@/pages/InviteAccept"));

export default function App(): JSX.Element {
  return (
    <div className="flex min-h-screen flex-col">
      <Header />
      <main className="flex-1">
        <Suspense fallback={<div className="p-6"><LoadingState /></div>}>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route path="/invites/:token" element={<InviteAccept />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <Dashboard />
                </ProtectedRoute>
              }
            />
            <Route
              path="/profile"
              element={
                <ProtectedRoute>
                  <Profile />
                </ProtectedRoute>
              }
            />
            <Route
              path="/boards/:id"
              element={
                <ProtectedRoute>
                  <BoardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/boards/:id/settings"
              element={
                <ProtectedRoute>
                  <BoardSettings />
                </ProtectedRoute>
              }
            />
            <Route path="*" element={<div className="p-6">404</div>} />
          </Routes>
        </Suspense>
      </main>
    </div>
  );
}
