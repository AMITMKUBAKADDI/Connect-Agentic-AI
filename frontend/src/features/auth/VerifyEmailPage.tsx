import { Link, useLocation } from "react-router-dom";
import { MailCheck } from "lucide-react";
import { Card } from "@/components/ui";

export function VerifyEmailPage() {
  const location = useLocation();
  const email = (location.state as { email?: string } | null)?.email;

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 p-4">
      <Card className="w-full max-w-md p-8 text-center">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
          <MailCheck className="h-6 w-6" />
        </div>
        <h1 className="text-lg font-bold text-slate-900">Check your inbox</h1>
        <p className="mt-2 text-sm text-slate-600">
          We sent a verification link{email ? ` to ${email}` : ""}. Confirm your email address, then return to sign in.
        </p>
        <Link to="/login" className="mt-6 inline-block text-sm font-medium text-blue-600 hover:underline">
          Back to sign in
        </Link>
      </Card>
    </div>
  );
}
