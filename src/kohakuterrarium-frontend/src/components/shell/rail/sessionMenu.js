/**
 * Rows of a saved session's context menu, as the native menu draws them.
 */

/**
 * Menu items for one saved session row: Delete only.
 */
export function sessionMenuItems(t) {
  return [{ id: "delete", label: t("common.delete") }]
}
