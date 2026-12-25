/** What opens sounds and videos on each node, for every place of the page that shows or offers it. */

import { defineStore } from "pinia"
import { ref } from "vue"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { converterAPI } from "./converterApi.js"

const POLL_MS = 1000
const AMOUNT = /(\d+) of (\d+) MB/

const nameOf = (node) => node || "_host"

export const useConverterStore = defineStore("converter", () => {
  /** By node: `{value, error, busy}`; `value` is null until the node has answered. */
  const nodes = ref({})
  const timers = {}
  const asked = {}

  const of = (node) => nodes.value[nameOf(node)] || { value: null, error: "", busy: false }

  function put(name, change) {
    nodes.value = { ...nodes.value, [name]: { ...of(name), ...change } }
  }

  /** Take over what `ask` answers, unless something newer was asked; read on while it is downloaded. */
  async function take(name, ask) {
    const mine = (asked[name] = (asked[name] || 0) + 1)
    clearTimeout(timers[name])
    try {
      const value = await ask(name)
      if (mine !== asked[name]) return
      put(name, { value, error: "" })
    } catch (err) {
      if (mine === asked[name]) put(name, { error: apiErrorDetail(err) })
    }
    if (mine === asked[name] && of(name).value?.status === "setting_up") {
      timers[name] = setTimeout(() => take(name, converterAPI.read), POLL_MS)
    }
  }

  async function run(name, ask) {
    put(name, { busy: true })
    await take(name, ask)
    put(name, { busy: false })
  }

  return {
    nodes,
    of,
    look: (node) => take(nameOf(node), converterAPI.read),
    setUp: (node) => run(nameOf(node), converterAPI.setUp),
    remove: (node) => run(nameOf(node), converterAPI.remove),
  }
})

/** How far the download is, in words. */
export function progressText(state, t) {
  const [, now, of] = AMOUNT.exec(state.stage || "") || []
  return of ? t("converter.progress", { now, of }) : t("converter.starting")
}
