"use client";

import { AlertTriangle, ChefHat, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";

export default function AppError({
  error,
  reset
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Log the raw error (including its stack) only in development so it never
    // reaches the production browser console.
    if (process.env.NODE_ENV !== "production") {
      console.error(error);
    }
  }, [error]);

  return (
    <main className="error-page">
      <div className="error-page-content">
        <span className="error-page-icon" aria-hidden="true">
          <AlertTriangle />
        </span>
        <p className="eyebrow">NutriWell Kitchen</p>
        <h1>This screen could not be prepared</h1>
        <p>
          Your saved data was not changed. Try loading this screen again, or return to the recipe workspace.
        </p>
        <div className="actions">
          <button type="button" className="primary-action" onClick={reset}>
            <RefreshCw aria-hidden="true" />
            Try again
          </button>
          <Link className="secondary-action" href="/">
            <ChefHat aria-hidden="true" />
            Return to kitchen
          </Link>
        </div>
      </div>
    </main>
  );
}
