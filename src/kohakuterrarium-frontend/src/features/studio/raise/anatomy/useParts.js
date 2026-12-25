/** The seven parts of the creature that is loaded, in words; its unsaved draft counts. */

import { computed } from "vue"

import { workspaceModules } from "@/features/studio/app/studioKinds"
import { describe } from "@/features/studio/raise/anatomy/describe"
import { unsavedParts, withDraft } from "@/features/studio/raise/anatomy/draft"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"

export function useParts() {
  const { t, describe: inWords } = useI18n()
  const creature = useStudioCreatureStore()
  const catalog = useStudioCatalogStore()
  const ws = useStudioWorkspaceStore()

  /** The words for `{ config, prompts }`, which the open creature is, was or shall be. */
  function told({ config, prompts }) {
    return describe({
      t,
      path: creature.saved?.path,
      described: inWords(ws.creatures.find((one) => one.path === creature.saved?.path)),
      config,
      prompt: prompts?.[config.system_prompt_file] ?? config.system_prompt ?? "",
      effective: withDraft(creature.effective, creature.saved?.config, config),
      models: catalog.models,
      teams: ws.summary?.terrariums || [],
      own: workspaceModules(ws.summary),
      pluginOf: (name) => {
        const plugin = catalog.pluginByName(name)
        return plugin && { ...plugin, description: inWords(plugin) }
      },
    })
  }
  const parts = computed(() => (creature.draft ? told(creature.draft) : []))
  const unsaved = computed(() => unsavedParts(creature.saved, creature.draft))
  return { parts, unsaved, told }
}
