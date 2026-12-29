<template>
  <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
    <KField v-if="!saysEffort(controller.llm)" :label="t('studio.creature.identity.reasoning')" :hint="t('studio.creature.identity.reasoningHint')">
      <KSelect :model-value="reasoningValue" :options="reasoningOptions" @update:model-value="patchController('reasoning_effort', $event)" />
    </KField>
    <KField :label="t('studio.creature.identity.temperature')" :hint="t('studio.creature.identity.temperatureHint')">
      <KInput :model-value="temperatureValue" type="number" :placeholder="t('studio.creature.identity.temperatureDefault')" @update:model-value="onTemperature($event)" />
    </KField>
  </div>
</template>

<script setup>
import { computed } from "vue"

import KField from "@/features/studio/common/KField.vue"
import KInput from "@/design/form/KInput.vue"
import KSelect from "@/design/form/KSelect.vue"
import { saysEffort } from "@/features/studio/common/modelChoice"
import { useI18n } from "@/platform/i18n/i18n"

/** How hard, unless its options say it, and how freely the model of the creature thinks. Both are read from `controller.*`, else from the top of the config. */
const { t } = useI18n()

const props = defineProps({
  config: { type: Object, default: () => ({}) },
})
const emit = defineEmits(["patch"])

const EFFORTS = ["none", "minimal", "low", "medium", "high", "xhigh"]
const reasoningOptions = computed(() => [{ value: "", label: t("studio.creature.identity.inheritDefault") }, ...EFFORTS.map((value) => ({ value, label: value }))])

const controller = computed(() => props.config.controller || {})
const reasoningValue = computed(() => controller.value.reasoning_effort ?? props.config.reasoning_effort ?? "")
const temperatureValue = computed(() => String(controller.value.temperature ?? props.config.temperature ?? ""))

function patchController(key, value) {
  emit("patch", `controller.${key}`, value === "" ? undefined : value)
}

function onTemperature(v) {
  const n = Number(v)
  patchController("temperature", v === "" || !Number.isFinite(n) ? undefined : n)
}
</script>
