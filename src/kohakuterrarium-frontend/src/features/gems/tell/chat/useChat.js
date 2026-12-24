/** The chat apps of one Gem: what can be connected, its bots and their places. */

import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { problemText } from "@/features/gems/tell/chat/problem"
import { gemsAPI } from "@/features/gems/api"
import { useLocaleStore } from "@/platform/i18n/locale"
import { apiErrorDetail } from "@/platform/api/apiErrors"

// Somebody writes in the chat app now and looks here for the place.
const SOON_MS = 2000
const LOOK_MS = 10000

export function useChat(id) {
  const apps = ref([])
  const bots = ref([])
  const loaded = ref(false)
  // This KT knows no chat apps.
  const missing = ref(false)
  const error = ref("")
  const waits = computed(() => bots.value.some((bot) => bot.pair || !bot.places.length))
  const locale = useLocaleStore()
  const appOf = (name) => apps.value.find((app) => app.name === name) || null
  let timer = null
  let ended = false

  async function load() {
    try {
      const answer = await gemsAPI.chat(id)
      apps.value = answer.apps
      bots.value = answer.links
    } catch (err) {
      if (err?.response?.status === 404) missing.value = true
      else if (!loaded.value) error.value = apiErrorDetail(err)
    } finally {
      loaded.value = true
    }
  }

  async function look() {
    if (document.visibilityState === "visible") await load()
    if (!ended && !missing.value) timer = setTimeout(look, waits.value ? SOON_MS : LOOK_MS)
  }

  /** Do something, then show what became of it; false with `error` when it was refused. */
  async function act(request, app) {
    error.value = ""
    try {
      await request
    } catch (err) {
      const { problem } = err?.response?.data || {}
      error.value = problem ? problemText(problem, appOf(app), locale.current) : apiErrorDetail(err)
      return false
    }
    await load()
    return true
  }

  const connect = (app, token) =>
    act(gemsAPI.addBot(id, { app, token, language: locale.current || "en" }), app)

  onMounted(look)
  onBeforeUnmount(() => {
    ended = true
    clearTimeout(timer)
  })

  return {
    apps,
    bots,
    loaded,
    missing,
    error,
    load,
    connect,
    appOf,
    check: (bot) => act(gemsAPI.checkBot(id, bot.id), bot.app),
    disconnect: (bot) => act(gemsAPI.removeBot(id, bot)),
    changePlace: (bot, place, values) => act(gemsAPI.changePlace(id, bot, place, values)),
    removePlace: (bot, place) => act(gemsAPI.removePlace(id, bot, place)),
  }
}
