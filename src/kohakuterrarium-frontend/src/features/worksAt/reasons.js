/** Why a place does not answer, in the words of the page. */

const KNOWN = new Set([
  "login",
  "locked",
  "host_unknown",
  "host_changed",
  "host_differs",
  "closed",
  "no_name",
  "no_answer",
  "no_ssh",
  "no_docker",
  "docker_off",
  "no_container",
  "container_off",
  "no_python",
  "not_linux",
  "not_calling",
])

/** `label` is what the place is called, for a reason that names nothing itself. */
export function reasonText(reason, t, label = "") {
  if (!reason) return ""
  if (!KNOWN.has(reason.code)) return reason.message || ""
  return t(`worksAt.why.${reason.code}`, {
    host: reason.host || reason.name || label,
    detail: reason.message || "",
  })
}

/** The reason in a refused request, or what it says otherwise. */
export function refusalText(error, t) {
  const told = error?.response?.data
  if (told?.reason?.code) return reasonText(told.reason, t)
  const detail = told?.detail
  return (
    (typeof detail === "string" && detail) || detail?.message || error?.message || String(error)
  )
}
