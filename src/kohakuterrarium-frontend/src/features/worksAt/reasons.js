/** Why a place does not answer, in the words of the page. */

import { signsShown } from "@/design/format/signs"

const KNOWN = new Set([
  "login",
  "locked",
  "host_unknown",
  "host_changed",
  "host_differs",
  "no_list",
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
  "not_open",
])

/** `label` is what the place is called, for a reason that names nothing itself. */
export function reasonText(reason, t, label = "") {
  if (!reason) return ""
  const host = reason.host || reason.name || label
  // Without a line to paste the sentence says what to do by hand.
  if (reason.code === "host_changed" && !reason.do)
    return t("worksAt.why.host_changed_file", { host })
  if (KNOWN.has(reason.code)) return t(`worksAt.why.${reason.code}`, { host })
  return host ? t("worksAt.why.failed", { host }) : reason.message || ""
}

/** What the program said itself, where the sentence of {@link reasonText} tells less. */
export function rawReason(reason) {
  if (!reason) return ""
  const isPlain = KNOWN.has(reason.code) && reason.code !== "closed"
  return reason.detail || (isPlain ? "" : reason.message || "")
}

/** The reason in a refused request, or what it says otherwise. */
export function refusalText(error, t) {
  const told = error?.response?.data
  if (told?.reason?.code) return signsShown(reasonText(told.reason, t))
  const detail = told?.detail
  return signsShown(
    (typeof detail === "string" && detail) || detail?.message || error?.message || String(error),
  )
}
