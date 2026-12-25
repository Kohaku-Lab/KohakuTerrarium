import { onBeforeUnmount, onMounted, reactive } from "vue"

import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { probeHost } from "@/platform/hosts/probe"
import { whatAnswers } from "@/platform/hosts/computer"

/**
 * What each saved server answers, asked when the page opens and on `ask(id)`.
 * `answers` maps the id, or "" for the page's own server, to the answer of
 * `probeHost`; none while a server is asked for the first time. A computer that the phone
 * app opens at its own page is only asked whether it is there.
 */
export function useHostAnswers() {
  const hosts = useHostsStore()
  const auth = useAuthStore()
  const answers = reactive({})
  let here = true

  async function ask(id) {
    const active = id === hosts.activeHostId
    const own = { ...hosts.pageHost, url: "" }
    const host = id === null ? own : hosts.hosts.find((h) => h.id === id)
    if (!host) return
    const answer = await (host.ownPage ? look(host) : active ? auth.check() : probeHost(host))
    if (here) answers[id || ""] = answer
  }

  const look = async ({ url }) => ({
    status: (await whatAnswers(url)) ? "answers" : "unreachable",
  })

  onMounted(() => [null, ...hosts.hosts.map((h) => h.id)].forEach(ask))
  onBeforeUnmount(() => (here = false))
  return { answers, ask }
}
