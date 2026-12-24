import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/** Open the reading view of a saved session, given as a `historyRow`. */
export function openSaved(row) {
  useTabsStore().openTab({
    kind: "session-viewer",
    id: `session:${row.key}`,
    name: row.key,
    config_name: row.label,
  })
}
