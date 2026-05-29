import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useAcceptInvite } from "@/api/queries";
import { unwrapError } from "@/api/client";
import { useAuthStore } from "@/store/auth";
import { ErrorState, LoadingState } from "@/components/ErrorState";

export default function InviteAccept(): JSX.Element {
  const { token = "" } = useParams<{ token: string }>();
  const navigate = useNavigate();
  const isAuth = useAuthStore((s) => Boolean(s.access_token));
  const accept = useAcceptInvite();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isAuth) {
      navigate("/login", { state: { from: `/invites/${token}` } });
      return;
    }
    accept
      .mutateAsync(token)
      .then((board) => navigate(`/boards/${board.id}`))
      .catch(async (e) => setError(await unwrapError(e)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, isAuth]);

  if (error) return <div className="mx-auto mt-24 max-w-md p-6"><ErrorState message={error} /></div>;
  return <div className="mx-auto mt-24 max-w-md p-6"><LoadingState /></div>;
}
