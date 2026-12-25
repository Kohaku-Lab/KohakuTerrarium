/** How the pages about servers name one, and say how it is. */

import { inPhoneApp, onThisPhone } from "@/platform/device/phoneApp"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { pageOrigin, shownAddress } from "@/platform/hosts/address"
import { useHostsStore } from "@/platform/hosts/hosts"
import { sameComputer } from "@/platform/hosts/sameComputer"

const STATUS = {
  ok: { dot: "bg-aquamarine", key: "hosts.status.ok" },
  page: { dot: "bg-amber", key: "hosts.status.page" },
  token: { dot: "bg-amber", key: "hosts.status.token" },
  login: { dot: "bg-amber", key: "hosts.status.login" },
  answers: { dot: "bg-aquamarine", key: "appPlace.answers" },
  rests: { dot: "bg-warm-300 dark:bg-warm-600", key: "appPlace.rests" },
  unreachable: { dot: "bg-coral", key: "hosts.status.unreachable" },
  mixed: { dot: "bg-coral", key: "hosts.status.mixed" },
  notKt: { dot: "bg-coral", key: "hosts.status.notKt" },
}
const ASKING = { dot: "bg-warm-300 dark:bg-warm-600", key: "hosts.status.asking" }

export function useHostWords() {
  const { t } = useI18n()

  const auth = useAuthStore()

  /** The name of a saved server; the page's own one is this phone, this computer or this server. */
  const hostName = (host) => {
    if (host.id !== null) return host.name === host.url ? shownAddress(host.url) : host.name
    if (onThisPhone()) return t("appPlace.thisPhone")
    if (inPhoneApp() && auth.hostName) return auth.hostName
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
    if (["ok", "login", "page", "answers"].includes(answer.status)) return ""
    return t(`hosts.problem.${answer.status}`)
  }
  /** Where the KT on the page runs, in one line. */
  const whereRuns = () => {
    const hosts = useHostsStore()
    if (hosts.isSameOrigin && onThisPhone()) return t("appPlace.here")
    const told = hosts.isSameOrigin && auth.hostName
    return t("appPlace.at", { name: told || hostName(hosts.loginHost) })
  }
  return { hostName, hostStatus, hostProblem, whereRuns }
}
