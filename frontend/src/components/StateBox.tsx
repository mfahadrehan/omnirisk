import { ApiError } from "../api";

export function Loading({ text = "Loading..." }: { text?: string }) {
  return <div className="state state-loading" role="status">{text}</div>;
}

// Shows a backend-unreachable ("service down") message differently from an error the backend returned.
export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const down = error instanceof ApiError && error.kind === "network";
  const message = error instanceof Error ? error.message : String(error);
  return (
    <div className={`state ${down ? "state-down" : "state-error"}`} role="alert">
      <strong>{down ? "Service down" : "Something went wrong"}</strong>
      <div>{message}</div>
      {down && <div className="hint">Start everything with <code>.\scripts\start-all.ps1</code>, then try again.</div>}
      {onRetry && <button type="button" onClick={onRetry}>Try again</button>}
    </div>
  );
}
