type RunState = { id: string; status: string; created: number };
type Window = { lastActive: number; firstFinished: number };

const pending = new Map<string, number>();
const completed = new Map<string, Window>();
const storageKey = (id: string) => "necropatch.duration.v1." + id;

export function isActive(status: string) {
  return ["queued", "running", "cancelling"].includes(status);
}

export function trackSubmission(id: string) {
  pending.set(id, 0);
}

export function observeRun(run: RunState) {
  if (completed.has(run.id)) return;
  const now = Date.now() / 1000;
  if (isActive(run.status)) {
    pending.set(run.id, now);
    return;
  }
  const lastActive = pending.get(run.id);
  if (lastActive === undefined) return;
  const interval = { lastActive, firstFinished: now };
  pending.delete(run.id);
  completed.set(run.id, interval);
  try {
    sessionStorage.setItem(storageKey(run.id), JSON.stringify(interval));
  } catch { /* In-memory timing still works when storage is unavailable. */ }
}

export function duration(run: RunState) {
  if (isActive(run.status)) {
    const seconds = Math.max(0, Math.floor(Date.now() / 1000 - run.created));
    return { text: seconds + " s", title: "Elapsed since submission" };
  }
  let interval = completed.get(run.id);
  if (!interval) {
    try {
      interval = JSON.parse(sessionStorage.getItem(storageKey(run.id)) || "null");
    } catch { /* A historical run can have no observed completion. */ }
  }
  if (!interval || !Number.isFinite(interval.firstFinished)) {
    return { text: "—", title: "No completion timestamp or browser observation available" };
  }
  const from = Math.max(0, Math.floor(interval.lastActive - run.created));
  const until = Math.max(from, Math.ceil(interval.firstFinished - run.created));
  return {
    text: from ? from + "–" + until + " s" : "≤ " + until + " s",
    title: "Duration bounded by the last active and first finished observations in this browser"
  };
}
