/** Which model hears now, and the way from a message box to choosing another. */

import { ref } from "vue"

import { useAuthStore } from "@/platform/hosts/auth"
import { voiceAPI } from "@/platform/api/voice"
import { openSettingsSection } from "@/state/settings/settingsNav"

/** The model that hears, with the service it belongs to; "" while it is not known. */
export const hearingModel = ref("")

/** Whether nobody counts what it is asked, as on the computer of KT. */
export const hearsNear = ref(false)

/** Find it out anew, and give it. */
export async function lookForModel() {
  try {
    const { model, usual, models } = await voiceAPI.settings()
    const found = models.find((one) => one.selector === (model || usual))
    hearingModel.value = [found?.name, found?.provider_title].filter(Boolean).join(" · ")
    hearsNear.value = !!found?.near
  } catch {
    hearingModel.value = ""
    hearsNear.value = false
  }
  return hearingModel.value
}

/** Whether the list of models is to be opened as soon as Settings show it. */
export const choiceWanted = ref(false)

/** Lead to the list of models, or who may not choose to the voice settings of their own. */
export function chooseModel() {
  if (!useAuthStore().mayChangeHost) return openSettingsSection("voice")
  choiceWanted.value = true
  openSettingsSection("models", { anchor: "voice-model" })
}

/** Lead to the keys of the services, or who may not change them to the voice settings of their own. */
export const changeKey = () =>
  openSettingsSection(useAuthStore().mayChangeHost ? "providers" : "voice")
