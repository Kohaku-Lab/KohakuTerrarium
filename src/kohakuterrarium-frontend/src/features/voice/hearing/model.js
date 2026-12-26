/** Which model hears now, and the way from a message box to choosing another. */

import { ref } from "vue"

import { voiceAPI } from "@/platform/api/voice"
import { openSettingsSection } from "@/state/settings/settingsNav"

/** The model that hears, with the service it belongs to; "" while it is not known. */
export const hearingModel = ref("")

/** Find it out anew, and give it. */
export async function lookForModel() {
  try {
    const { model, usual, models } = await voiceAPI.settings()
    const found = models.find((one) => one.selector === (model || usual))
    hearingModel.value = [found?.name, found?.provider_title].filter(Boolean).join(" · ")
  } catch {
    hearingModel.value = ""
  }
  return hearingModel.value
}

/** Whether the choice is to be opened as soon as Settings show it. */
export const choiceWanted = ref(false)

export function chooseModel() {
  choiceWanted.value = true
  openSettingsSection("models", { anchor: "voice" })
}
