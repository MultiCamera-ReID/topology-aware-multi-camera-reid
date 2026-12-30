export function reviewStatus(state: string, expired: boolean, issues: boolean, complete: boolean) {
  if (state === "cancelled" || state === "paused" || state === "failed") return state.charAt(0).toUpperCase() + state.slice(1);
  if (expired) return "Expired";
  if (state === "index changed") return "Index changed";
  if (!complete) return "Finding matches";
  return issues || state === "partial" || state === "partial_results" ? "Partial results" : "Search finished";
}
