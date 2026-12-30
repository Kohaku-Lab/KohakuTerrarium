import { onBeforeUnmount, onMounted, ref, watch } from "vue"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { voiceAPI } from "@/platform/api/voice"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** How often a download is looked at. */
const LOOK_MS = 1000

/** The models for speech and the words of the user: `settings` of the server, null until read;
 * `settled` once the first reading ended, also without an answer. */
export function useVoiceSettings() {
  const settings = ref(null)
  const settled = ref(false)
  const busy = ref(false)
  const error = ref("")
  let timer = 0

  async function load() {
    try {
      settings.value = await voiceAPI.settings()
    } catch {
      /* An older server has none. */
    }
    settled.value = true
  }

  async function perform(call) {
    busy.value = true
    error.value = ""
    try {
      await call()
      return true
    } catch (err) {
      error.value = apiErrorDetail(err)
      return false
    } finally {
      busy.value = false
    }
  }
  const take = (call) => perform(async () => (settings.value = await call()))
  const takeLocal = (local) => (settings.value = { ...settings.value, local })

  const fetches = () => settings.value?.local.some((one) => one.status === "fetching")
  watch(fetches, (on) => {
    clearInterval(timer)
    if (on) timer = setInterval(look, LOOK_MS)
  })
  async function look() {
    try {
      takeLocal(await voiceAPI.local())
      if (!fetches()) await load()
    } catch {
      /* The next look may be answered. */
    }
  }

  onMounted(load)
  onBeforeUnmount(() => clearInterval(timer))
  useServerChanged(["settings", "packages"], load)

  return {
    settings,
    settled,
    busy,
    error,
    choose: (model) => take(() => voiceAPI.choose(model)),
    addModel: (model) =>
      perform(async () => {
        await voiceAPI.addModel(model)
        await load()
      }),
    removeModel: ({ provider, model }) => take(() => voiceAPI.removeModel(provider, model)),
    addService: (name, key) => take(() => voiceAPI.addService(name, key)),
    saveWords: (words) =>
      perform(async () => {
        const kept = await voiceAPI.saveWords(words)
        settings.value = { ...settings.value, words: kept.words }
      }),
    download: (id) => perform(async () => takeLocal(await voiceAPI.download(id))),
    stopDownload: (id) => perform(async () => takeLocal(await voiceAPI.stopDownload(id))),
    deleteLocal: (id) =>
      perform(async () => {
        await voiceAPI.deleteLocal(id)
        await load()
      }),
  }
}
