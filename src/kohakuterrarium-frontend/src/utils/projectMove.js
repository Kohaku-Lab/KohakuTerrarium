const refusalCodes = new Set([
  "external_creature_unsupported",
  "remote_node_unsupported",
  "mixed_node_unsupported",
  "mixed_workspace_unsupported",
  "target_missing",
  "cross_node_move",
  "sandbox_pinned",
  "pwd_unchanged",
  "pwd_change_pending",
  "workspace_unavailable",
])

export const PROJECT_MOVE_HINT = "projectDrag.pendingHint"

export function projectMoveMessage(t, code, detail) {
  if (refusalCodes.has(code)) return t(`projectDrag.${code}`)
  if (code === "pwd_change_failed") return t("projectDrag.moveFailed")
  return detail || t("projectDrag.moveFailed")
}

export function isProjectMovePendingError(error) {
  return error?.response?.status === 409 && error.response.data?.code === "pwd_change_pending"
}
