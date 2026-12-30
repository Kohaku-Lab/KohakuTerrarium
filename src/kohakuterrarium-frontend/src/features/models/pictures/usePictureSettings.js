import { onMounted, ref } from "vue"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { settingsAPI } from "@/platform/api/api"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** The picture model of every creature, and all there are: `settings` of the server, null until
 * read; `settled` once the first reading ended, also without an answer. */
export function usePictureSettings() {
  const settings = ref(null)
  const settled = ref(false)
  const busy = ref(false)
  const error = ref("")

  async function load() {
    try {
      settings.value = await settingsAPI.getPictureSettings()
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

  const save = (changes) =>
    perform(async () => (settings.value = await settingsAPI.savePictureSettings(changes)))
  const add = (model) =>
    perform(async () => {
      await settingsAPI.addPictureModel(model)
      await load()
    })
  const remove = ({ provider, model }) =>
    perform(async () => (settings.value = await settingsAPI.removePictureModel(provider, model)))

  onMounted(load)
  useServerChanged(["settings", "packages"], load)

  return { settings, settled, busy, error, load, save, add, remove }
}
