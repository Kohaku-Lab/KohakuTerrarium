<template>
  <div :data-locked-provider="group.name">
    <div class="px-4 py-1.5 min-h-11 flex items-center gap-3">
      <component :is="group.models.length ? 'button' : 'div'" :type="group.models.length ? 'button' : undefined" class="flex-1 min-w-0 flex flex-wrap items-center gap-x-2 text-left" :aria-expanded="group.models.length ? open : undefined" @click="folded = open">
        <span class="kt-text-body text-warm-700 dark:text-warm-200 [overflow-wrap:anywhere]">{{ group.label }}</span>
        <span v-if="group.models.length" class="inline-flex items-center gap-1 kt-text-caption text-warm-500">{{ t("settings.models.howMany", { count: group.models.length }) }}<span :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" /></span>
      </component>
      <KButton size="sm" :aria-label="`${t(group.signIn ? 'settings.models.signIn' : 'settings.models.addKey')}: ${group.label}`" data-connect @click="emit('configure', group.name)">{{ t(group.signIn ? "settings.models.signIn" : "settings.models.addKey") }}</KButton>
    </div>
    <OlderPackage v-if="group.newer" :provider="group" class="px-4 pb-2" />
    <div v-if="open" class="border-t border-[var(--v2-line)] divide-y divide-[var(--v2-line)]">
      <ModelRow v-for="model in group.models" :key="presetKey(model)" :model="model" :uses="usesOf(model)" dimmed :actions="false" @open="emit('open', model)" />
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import ModelRow from "@/features/settings/models/list/ModelRow.vue"
import OlderPackage from "@/features/models/inventory/OlderPackage.vue"
import { presetKey } from "@/features/settings/models/presetModel"
import { useI18n } from "@/platform/i18n/i18n"

/** A provider that is not connected, on one line; its models show on demand, and when a search found them. */
const props = defineProps({
  group: { type: Object, required: true },
  usesOf: { type: Function, required: true },
  all: Boolean,
})
const emit = defineEmits(["open", "configure"])

const { t } = useI18n()
const folded = ref(null) // null until the user folds or unfolds it
const open = computed(() => props.group.models.length > 0 && (folded.value === null ? props.all : !folded.value))
</script>
