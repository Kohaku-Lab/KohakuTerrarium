/**
 * What the setup offers: creatures, models, the standard model, projects and the times of each
 * rhythm. Each comes by itself; `known` tells which have been asked for and answered.
 */

import { onMounted, reactive } from "vue"

import { gemsAPI } from "@/state/gems/api"
import { nameOf } from "@/features/gems/model/diary"
import { projectLabel } from "@/state/sessions/projects/projectName"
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
    memory: "ready",
  })
  const known = reactive({
    creatures: false,
    models: false,
    standard: false,
    projects: false,
    options: false,
  })

  // One list that cannot be had leaves the others usable.
  const ask = (name, request, take) =>
    request.then(take, () => {}).finally(() => (known[name] = true))

  function load() {
    ask("creatures", configAPI.listCreatures(), (rows) => (choices.creatures = rows || []))
    ask("models", configAPI.getModels(), (rows) => {
      choices.models = (rows || [])
        .filter((one) => one.available)
        .map((one) => (one.provider ? `${one.provider}/${one.name}` : one.name))
    })
    ask("standard", settingsAPI.getDefaultModel(), (answer) => {
      choices.standard = answer?.default_model || answer?.name || ""
    })
    ask("projects", projectsAPI.list(), ({ projects }) => {
      choices.projects = (projects || [])
        .filter((one) => !one.hidden && (one.node || LOCAL) === LOCAL)
        .map((one) => ({ path: one.path, name: projectLabel(one) || nameOf(one.path) }))
    })
    ask("options", gemsAPI.options(), ({ rhythms, everywhere, git, memory }) => {
      choices.memory = memory || "ready"
      choices.git = git === true
      choices.everywhere = everywhere !== false
      choices.slots = Object.fromEntries(rhythms.map((one) => [one.id, one.slots]))
    })
  }

  onMounted(load)
  useServerChanged(["settings", "packages"], load)
  return { choices, known }
}
