/** What the setup offers: creatures, models, the standard model, projects and the times of each rhythm. */

import { onMounted, reactive, ref } from "vue"

import { gemsAPI } from "@/features/gems/api"
import { configAPI, projectsAPI, settingsAPI } from "@/utils/api"

const LOCAL = "_host"
const nameOf = (path) => path.split(/[\\/]/).filter(Boolean).at(-1) || path

export function useChoices() {
  const choices = reactive({
    creatures: [],
    models: [],
    standard: "",
    projects: [],
    slots: {},
    everywhere: true,
  })
  const ready = ref(false)

  // One list that cannot be had leaves the others usable.
  const ask = (request, take) => request.then(take, () => {})

  onMounted(async () => {
    await Promise.all([
      ask(configAPI.listCreatures(), (rows) => (choices.creatures = rows || [])),
      ask(configAPI.getModels(), (rows) => {
        choices.models = (rows || [])
          .filter((one) => one.available)
          .map((one) => (one.provider ? `${one.provider}/${one.name}` : one.name))
      }),
      ask(settingsAPI.getDefaultModel(), (answer) => {
        choices.standard = answer?.default_model || answer?.name || ""
      }),
      ask(projectsAPI.list(), ({ projects }) => {
        choices.projects = (projects || [])
          .filter((one) => !one.hidden && (one.node || LOCAL) === LOCAL)
          .map((one) => ({ path: one.path, name: one.name || nameOf(one.path) }))
      }),
      ask(gemsAPI.options(), ({ rhythms, everywhere }) => {
        choices.everywhere = everywhere !== false
        choices.slots = Object.fromEntries(rhythms.map((one) => [one.id, one.slots]))
      }),
    ])
    ready.value = true
  })
  return { choices, ready }
}
