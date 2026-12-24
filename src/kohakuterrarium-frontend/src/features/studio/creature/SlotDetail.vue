<template>
  <div class="flex flex-col gap-3 kt-text-body">
    <div class="flex items-center gap-2">
      <div :class="[kindIcon, 'kt-text-title text-iolite dark:text-iolite-light']" />
      <div class="flex-1 min-w-0">
        <div class="font-mono font-semibold text-warm-800 dark:text-warm-200 truncate">
          {{ name }}
        </div>
        <div class="kt-text-micro text-warm-500 uppercase tracking-wider">
          {{ kind }}
        </div>
      </div>
      <span v-if="inherited" class="kt-text-micro font-medium px-1.5 py-0.5 rounded bg-warm-200/60 dark:bg-warm-800/60 text-warm-500">{{ t("studio.creature.modules.inherited") }}</span>
    </div>

    <p v-if="description" class="kt-text-body text-warm-700 dark:text-warm-300 leading-relaxed">
      {{ description }}
    </p>
    <p v-else class="kt-text-caption text-warm-500 italic">
      {{ t("studio.creature.detail.noDescription") }}
    </p>

    <div class="kt-v2-line pt-2 border-t flex gap-2">
      <KButton v-if="!inherited" size="sm" variant="ghost" icon="i-carbon-trash-can" @click="onRemove">
        {{ t("studio.creature.detail.remove") }}
      </KButton>
      <KButton v-else size="sm" variant="secondary" icon="i-carbon-edit" :title="t('studioApp.override.hint')" data-test="detail-override" @click="creature.addModule(kind, name)">
        {{ t("studio.creature.modules.convertOverride") }}
      </KButton>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/features/studio/common/KButton.vue"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const catalog = useStudioCatalogStore()
const creature = useStudioCreatureStore()

const props = defineProps({
  kind: { type: String, required: true }, // tool | subagent | trigger | plugin
  name: { type: String, required: true },
  inherited: { type: Boolean, default: false },
})

const description = computed(() => {
  const e = props.kind === "tool" ? catalog.toolByName(props.name) : props.kind === "subagent" ? catalog.subagentByName(props.name) : props.kind === "trigger" ? catalog.triggerByName(props.name) : null
  return e?.description || ""
})

const kindIcon = computed(() => {
  switch (props.kind) {
    case "tool":
      return "i-carbon-tool-kit"
    case "subagent":
      return "i-carbon-bot"
    case "trigger":
      return "i-carbon-alarm"
    case "plugin":
      return "i-carbon-plug"
    default:
      return "i-carbon-document"
  }
})

function onRemove() {
  creature.removeModule(props.kind, props.name)
}
</script>
