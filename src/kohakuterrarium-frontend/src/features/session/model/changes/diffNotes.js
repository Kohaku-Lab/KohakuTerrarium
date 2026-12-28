/** What is said of a changed file beside its lines. Keys of `touch.files`. Pure functions. */

const REASONS = {
  not_a_repository: "noRepo",
  no_working_dir: "noFolder",
  timeout: "tooSlow",
  too_large: "tooLarge",
}

/** Why there is nothing to compare, for a `reason` of the server. */
export const reasonKey = (reason) => REASONS[reason] || "unreadable"

/** `{key, params}` for each thing to say; `diff` is the server's answer and `row` the file in its list. */
export function diffNotes(diff, row) {
  const { status, old_path: was, binary, reason, truncated, hunks = [] } = diff
  const nothing = !hunks.length && !binary && !reason
  return [
    status === "renamed" && { key: "was", params: { path: was || row?.old_path } },
    status === "conflicted" && { key: "conflict" },
    reason ? { key: reasonKey(reason) } : binary && { key: "binary" },
    row?.mode_changed && { key: "mode" },
    truncated && { key: "diffCut" },
    nothing && ["added", "deleted"].includes(status) && { key: "noLines" },
  ].filter(Boolean)
}
