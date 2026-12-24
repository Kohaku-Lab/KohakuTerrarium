import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/**
 * Open the reading view of a saved session, given as a `historyRow`; of one whose file is
 * damaged its row in History, where it says so and can be downloaded or deleted. One found
 * by what was `said` in it opens at the places of `search`.
 */
export function openSaved(row, search = "") {
  if (row.damage) {
    const tab = { kind: "saved-sessions", id: "saved-sessions", search: row.key, project: "" }
    return useTabsStore().openTab(tab)
  }
  useTabsStore().openTab({
    kind: "session-viewer",
    id: `session:${row.key}`,
    name: row.key,
    config_name: row.label,
    ...(row.said && search ? { search } : {}),
  })
}
