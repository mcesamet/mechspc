import { useEffect, useState } from "react";
import { request } from "./design";
import { post } from "./studyTools";

type Decisions = {
  enabled: boolean;
  events: {
    version: number;
    reviewer?: string;
    decision: "approve" | "withdraw";
    recorded: string;
    reason?: string;
  }[];
};

// Key the component by evidence ID so draft credentials and decisions cannot
// follow an edit to a different calculation.
export function CalculationReview({ subject, id, eligible }: {
  subject: object; id: string; eligible: boolean;
}) {
  const [history, show] = useState<Decisions>();
  const [revision, reload] = useState(0);
  const [message, notify] = useState("");
  const [saving, pending] = useState(false);
  const [expanded, expand] = useState(false);
  const latest = history?.events[0];
  const approved = latest?.decision === "approve";
  useEffect(() => {
    const ctrl = new AbortController();
    request("calculation-reviews/" + id, undefined, ctrl.signal)
      .then(data => { if (!ctrl.signal.aborted) show(data); })
      .catch(() => { if (!ctrl.signal.aborted) notify("Review history unavailable."); });
    return () => ctrl.abort();
  }, [id, revision]);

  return <section className="calculation-review" aria-label="Calculation review">
    <strong>Arithmetic review · {history ? approved ? "Approved" :
      latest ? "Withdrawn" : "Pending" : "Unconfirmed"}</strong>
    <p>Evidence <code title={id}>{id.slice(0, 16)}</code> · Applies only to the listed checks. Engineering sign-off is separate.</p>
    {history && !history.enabled && <p>Reviewer credentials are not configured on this server.</p>}
    {!eligible && <p>Approval requires agreement on every check and an in-tolerance timing bound.</p>}
    {history?.events.slice(0, expanded ? 50 : 3).map(event =>
      <p key={event.version}>
        {event.decision === "approve" ? "Approved" : "Withdrawn"}
        {event.reviewer && " by " + event.reviewer} · {event.recorded}
        {event.reason && <><br />{event.reason}</>}
      </p>)}
    {history && history.events.length > 3 &&
      <button type="button" onClick={() => expand(!expanded)}>{expanded ? "Show recent decisions" : "Show more decisions"}</button>}
    {message && <p role="status">{message}</p>}
    <button type="button" disabled={saving} onClick={() => {
      show(undefined); notify(""); reload(x => x + 1);
    }}>Refresh review</button>
    {history?.enabled && (eligible || approved) && <form autoComplete="off" onSubmit={async e => {
      e.preventDefault();
      if (saving) return;
      const form = e.currentTarget;
      const values = new FormData(form);
      const token = String(values.get("token") ?? "");
      const reason = String(values.get("reason") ?? "").trim();
      form.reset();
      if (!reason) return notify("Enter a reason for this decision.");
      pending(true);
      notify("");
      try {
        show(await post<Decisions>("calculation-reviews", {
          subject, evidence_id: id, previous: latest?.version ?? 0,
          decision: approved ? "withdraw" : "approve", reason,
        }, AbortSignal.timeout(12000), token));
      } catch (error) {
        show(undefined);
        notify((error instanceof Error ? error.message : "Review not confirmed") + " · Refresh to confirm status.");
      } finally { pending(false); }
    }}>
      <label>Review reason<input name="reason" required maxLength={300} /></label>
      <label>Reviewer token<input type="password" name="token" required minLength={32} autoComplete="off" /></label>
      {latest && !latest.reviewer && <button type="button" disabled={saving} onClick={async e => {
        const input = e.currentTarget.form!.elements.namedItem("token") as HTMLInputElement;
        if (!input.reportValidity()) return;
        const token = input.value;
        input.value = "";
        pending(true); notify("");
        try {
          const response = await fetch("/api/calculation-reviews/" + id, {
            cache: "no-store", headers: { Authorization: "Bearer " + token },
            signal: AbortSignal.timeout(12000),
          });
          if (!response.ok) throw Error();
          show(await response.json());
        } catch { notify("Cannot read review notes. Check your token and connection."); }
        finally { pending(false); }
      }}>View reviewer notes</button>}
      <button disabled={saving}>{approved ? "Withdraw approval" : "Approve checked arithmetic"}</button>
    </form>}
  </section>;
}
