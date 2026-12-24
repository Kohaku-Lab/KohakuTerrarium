<template>
  <section :data-provider="group.name">
    <header class="mb-1.5 px-1 flex items-center gap-2 min-h-7">
      <h4 class="kt-text-body font-medium text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]">{{ group.label }}</h4>
      <span class="flex-1 kt-text-caption text-warm-500 tabular-nums">{{ group.models.length || "" }}</span>
      <button v-if="group.listed && group.models.length" type="button" class="btn-icon !w-7 !h-7" :title="t('settings.models.add')" :aria-label="t('settings.models.add')" data-provider-add @click="emit('add', group.name)"><span class="i-carbon-add" /></button>
    </header>
    <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
      <ModelRow v-for="model in shown" :key="presetKey(model)" :model="model" :uses="usesOf(model)" :open="presetKey(model) === openKey" :narrow="narrow" @open="emit('open', model)" @use="(kind) => emit('use', kind, model)" @duplicate="emit('duplicate', model)" @remove="emit('remove', model)" />
      <div v-if="!group.models.length" class="px-4 py-1.5 min-h-11 flex items-center gap-3" data-no-model>
        <p class="flex-1 kt-text-body text-warm-500">{{ t("settings.models.noneYet") }}</p>
        <KButton size="sm" data-provider-add @click="emit('add', group.name)">{{ t("settings.models.add") }}</KButton>
      </div>
      <button v-if="group.models.length > shown.length || unfolded" type="button" class="w-full min-h-10 px-4 flex items-center gap-2 kt-text-caption text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" :aria-expanded="unfolded" data-more-models @click="unfolded = !unfolded"><span :class="unfolded ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" />{{ unfolded ? t("settings.models.fewer") : t("settings.models.more", { count: group.models.length - shown.length }) }}</button>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import ModelRow from "@/features/settings/models/list/ModelRow.vue"
import { presetKey } from "@/features/settings/models/presetModel"
import { useI18n } from "@/platform/i18n/i18n"

/** A provider that can be used, with its models; a long list shows its first ones. */
const props = defineProps({
  group: { type: Object, required: true },
  usesOf: { type: Function, required: true },
  openKey: { type: String, default: "" },
  all: Boolean, // a search shows everything it found
  narrow: Boolean,
})
const emit = defineEmits(["open", "use", "duplicate", "remove", "add"])

const FIRST = 6
const { t } = useI18n()
const unfolded = ref(false)
const shown = computed(() => (props.all || unfolded.value || props.group.models.length <= FIRST + 2 ? props.group.models : props.group.models.slice(0, FIRST)))
</script>
