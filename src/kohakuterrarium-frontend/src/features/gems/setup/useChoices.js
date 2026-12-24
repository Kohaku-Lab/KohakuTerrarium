/** What the setup offers: creatures, models, the standard model, projects and the times of each rhythm. */

import { onMounted, reactive, ref } from "vue"

import { gemsAPI } from "@/features/gems/api"
import { nameOf } from "@/features/gems/model/diary"
import { projectLabel } from "@/features/shell/store/projectName"
import { configAPI, projectsAPI, settingsAPI } from "@/platform/api/api"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

const LOCAL = "_host"

export function useChoices() {
  const choices = reactive({
    creatures: [],
    models: [],
    standard: "",
    projects: [],
    slots: {},
    everywhere: true,
    git: false,
  })
  const ready = ref(false)

  // One list that cannot be had leaves the others usable.
  const ask = (request, take) => request.then(take, () => {})

  async function load() {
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
          .map((one) => ({ path: one.path, name: projectLabel(one) || nameOf(one.path) }))
      }),
      ask(gemsAPI.options(), ({ rhythms, everywhere, git }) => {
        choices.git = git === true
        choices.everywhere = everywhere !== false
        choices.slots = Object.fromEntries(rhythms.map((one) => [one.id, one.slots]))
      }),
    ])
    ready.value = true
  }

  onMounted(load)
  useServerChanged(["settings", "packages"], load)
  return { choices, ready }
}
