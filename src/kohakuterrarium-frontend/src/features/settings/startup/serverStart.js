/** Whether the KT server starts when its user logs in, for the pages that show or switch it. */

import { defineStore } from "pinia"
import { computed, ref } from "vue"

import api from "@/platform/api/api"
import { hasDesktopHost } from "@/platform/desktop/hostBridge"
import { watchRuntimeScope } from "@/platform/scope/runtimeScope"

const NONE = {
  supported: false,
  on: false,
  gone: "",
  to_outlive_logout: "",
  can_switch: false,
  // The computer the server runs on; empty for a page that is on it.
  computer: "",
}

export const useServerStartStore = defineStore("serverStart", () => {
  const state = ref(NONE)
  let stopScopeWatch = null
  let asked = 0

  /** The desktop app starts itself and has a switch of its own. */
  const relevant = computed(() => state.value.supported && !hasDesktopHost())
  const canOffer = computed(() => relevant.value && state.value.can_switch && !state.value.on)

  async function load() {
    const mine = ++asked
    const answer = await api.get("/app/at-login").catch(() => null)
    if (mine !== asked) return
    // An older server knows no such page and answers with something else.
    state.value = typeof answer?.data?.supported === "boolean" ? answer.data : NONE
  }

  /** Know it from now on, for this and every later host or login. */
  function follow() {
    if (stopScopeWatch) return void load()
    let first = true
    stopScopeWatch = watchRuntimeScope(
      () => {
        if (!first) state.value = NONE
        first = false
        void load()
      },
      { immediate: true },
    )
  }

  async function change(on) {
    const mine = ++asked
    const { data } = await api.put("/app/at-login", { on })
    if (mine === asked) state.value = data
  }

  return { state, relevant, canOffer, load, follow, change }
})
