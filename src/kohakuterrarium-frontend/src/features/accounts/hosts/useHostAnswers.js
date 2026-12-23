import { onBeforeUnmount, onMounted, reactive } from "vue"

import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { probeHost } from "@/platform/hosts/probe"

/**
 * What each saved server answers, asked when the page opens and on `ask(id)`.
 * `answers` maps the id, or "" for the page's own server, to the answer of
 * `probeHost`; none while a server is asked for the first time.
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
    const answer = active ? await auth.check() : await probeHost(host)
    if (here) answers[id || ""] = answer
  }

  onMounted(() => [null, ...hosts.hosts.map((h) => h.id)].forEach(ask))
  onBeforeUnmount(() => (here = false))
  return { answers, ask }
}
