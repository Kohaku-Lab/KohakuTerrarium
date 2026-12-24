import { computed } from "vue"

import { settingsAPI } from "@/platform/api/api"
import { useAuthStore } from "@/platform/hosts/auth"

/** Keeps a selector as the default model and answers it as the server writes it. */
async function saveDefault(selector) {
  return (await settingsAPI.setDefaultModel(selector)).default_model
}

/** How a model picker keeps its model for new creatures, or null where this account may not. */
export function useForNewCreatures() {
  const auth = useAuthStore()
  return computed(() => (auth.mayChangeHost ? saveDefault : null))
}
