<template>
  <div class="group/row relative" @contextmenu="openRowMenu">
    <button type="button" :data-control="`model.pick:${presetKey(model)}`" class="w-full min-h-11 max-md:min-h-13 px-4 py-2 flex items-center gap-3 text-left transition-colors hover:bg-warm-200/60 dark:hover:bg-warm-800" data-model-row @click="emit('open')">
      <span class="flex-1 min-w-0 flex flex-wrap items-center gap-x-2 gap-y-0.5">
        <span class="kt-text-body [overflow-wrap:anywhere]" :class="dimmed ? 'text-warm-600 dark:text-warm-300' : 'text-warm-800 dark:text-warm-100'">{{ model.name }}</span>
        <span v-if="uses.includes('default')" class="chip-aqua shrink-0" data-default-mark>{{ t("settings.models.isDefault") }}</span>
        <span v-if="uses.includes('compaction')" class="chip-aqua shrink-0">{{ t("settings.models.forCompaction") }}</span>
        <span v-if="mark" class="chip-warm shrink-0" :data-model-mark="mark">{{ t(`settings.models.mark.${mark}`) }}</span>
        <span v-if="newer" class="kt-text-caption text-warm-500 [overflow-wrap:anywhere]" data-newer-model>{{ t("settings.models.newer", { model: newer }) }}</span>
        <span v-if="idDiffers(model)" class="kt-text-caption font-mono text-warm-500 [overflow-wrap:anywhere]">{{ model.model }}</span>
      </span>
      <span v-if="model.max_context" class="shrink-0 kt-text-caption text-warm-500 tabular-nums transition-opacity" :class="actions && 'md:group-hover/row:opacity-0 md:group-focus-within/row:opacity-0 [@media(pointer:coarse)]:!opacity-100'">{{ t("settings.models.metaContext", { size: formatCount(model.max_context) }) }}</span>
      <span class="i-carbon-chevron-right shrink-0 text-warm-400" />
    </button>
    <div v-if="actions" class="absolute inset-y-0 right-10 hidden md:flex [@media(pointer:coarse)]:!hidden items-center gap-1 opacity-0 pointer-events-none group-hover/row:opacity-100 group-hover/row:pointer-events-auto focus-within:opacity-100 focus-within:pointer-events-auto">
      <KButton v-if="!dimmed && !uses.includes('default')" size="sm" :aria-label="`${t('settings.models.setAsDefault')}: ${model.name}`" data-row-default @click="emit('use', 'default')">{{ t("settings.models.setAsDefault") }}</KButton>
      <ModelMenu :model="model" :uses="uses" :usable="!dimmed" @use="(kind) => emit('use', kind)" @duplicate="emit('duplicate')" @remove="emit('remove')" />
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { openRowMenu } from "@/design/menu/rowMenu"
import KButton from "@/design/ActionButton.vue"
import { idDiffers } from "@/features/settings/models/list/modelGroups"
import ModelMenu from "@/features/settings/models/list/ModelMenu.vue"
import { formatCount, markOf, newerThan, presetKey } from "@/features/settings/models/presetModel"
import { useI18n } from "@/platform/i18n/i18n"

/** One model of the list on one line; what can be done with it shows under the pointer, for a finger on its page. */
const props = defineProps({
  model: { type: Object, required: true },
  uses: { type: Array, default: () => [] }, // "default" | "compaction"
  dimmed: Boolean,
  actions: { type: Boolean, default: true },
})
const emit = defineEmits(["open", "use", "duplicate", "remove"])

const { t } = useI18n()
const mark = computed(() => markOf(props.model))
const newer = computed(() => newerThan(props.model))
</script>
