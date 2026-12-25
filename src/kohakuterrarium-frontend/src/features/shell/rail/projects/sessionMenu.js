import { markEntries } from "@/features/history/list/markEntries"

/**
 * The entries of a saved session's context menu, as the native menu draws them too: pin it, put
 * it away, by its marks, and delete it when it is `deletable`.
 */
export function sessionMenuItems({ pinned, hidden, deletable, t }) {
  const items = markEntries({ pinned, hidden }).map(({ text, ...entry }) => ({
    ...entry,
    label: t(text),
  }))
  const remove = { id: "delete", icon: "i-carbon-trash-can", label: t("common.delete"), red: true }
  return deletable ? [...items, remove] : items
}
