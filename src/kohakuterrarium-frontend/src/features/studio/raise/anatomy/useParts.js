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
  const { t } = useI18n()
  const creature = useStudioCreatureStore()
  const catalog = useStudioCatalogStore()
  const ws = useStudioWorkspaceStore()

  const parts = computed(() => {
    if (!creature.draft) return []
    return describe({
      t,
      path: creature.saved?.path,
      config: creature.config,
      prompt: creature.systemPromptText,
      effective: withDraft(creature.effective, creature.saved?.config, creature.config),
      models: catalog.models,
      teams: ws.summary?.terrariums || [],
      own: workspaceModules(ws.summary),
      pluginOf: catalog.pluginByName,
    })
  })
  const unsaved = computed(() => unsavedParts(creature.saved, creature.draft))
  return { parts, unsaved }
}
