/** How the pages about servers name one, and say how it is. */

import { useI18n } from "@/platform/i18n/i18n"
import { pageOrigin, shownAddress } from "@/platform/hosts/address"
import { sameComputer } from "@/platform/hosts/sameComputer"

const STATUS = {
  ok: { dot: "bg-aquamarine", key: "hosts.status.ok" },
  page: { dot: "bg-amber", key: "hosts.status.page" },
  token: { dot: "bg-amber", key: "hosts.status.token" },
  login: { dot: "bg-amber", key: "hosts.status.login" },
  unreachable: { dot: "bg-coral", key: "hosts.status.unreachable" },
  mixed: { dot: "bg-coral", key: "hosts.status.mixed" },
  notKt: { dot: "bg-coral", key: "hosts.status.notKt" },
}
const ASKING = { dot: "bg-warm-300 dark:bg-warm-600", key: "hosts.status.asking" }

export function useHostWords() {
  const { t } = useI18n()

  /** The name of a saved server; the page's own one is this computer or this server. */
  const hostName = (host) => {
    if (host.id !== null) return host.name === host.url ? shownAddress(host.url) : host.name
    return t(sameComputer(pageOrigin()) ? "hosts.thisComputer" : "hosts.thisServer")
  }
  /** Dot and words for the answer of `probeHost`; none has come yet without one. */
  const hostStatus = (answer) => {
    const { dot, key } = STATUS[answer?.status] || ASKING
    return { dot, text: t(key) }
  }
  /** Why a server cannot be added or used, in a sentence. */
  const hostProblem = (answer) => {
    if (answer.status === "token") return answer.wrong ? t("hosts.token.wrong") : ""
    if (["ok", "login", "page"].includes(answer.status)) return ""
    return t(`hosts.problem.${answer.status}`)
  }
  return { hostName, hostStatus, hostProblem }
}
