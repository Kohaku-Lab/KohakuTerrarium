<template>
  <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
    <KField v-if="shows('reasoning')" :label="t('studio.creature.identity.reasoning')" :hint="t('studio.creature.identity.reasoningHint')">
      <KSelect :model-value="reasoningValue" :options="reasoningOptions" @update:model-value="patchController('reasoning_effort', $event)" />
    </KField>
    <KField v-if="shows('toolFormat')" :label="t('studio.creature.identity.toolFormat')" :hint="t('studio.creature.identity.toolFormatHint')">
      <KSelect :model-value="toolFormatValue" :options="toolFormatOptions" @update:model-value="patchController('tool_format', $event)" />
    </KField>
    <KField v-if="shows('temperature')" :label="t('studio.creature.identity.temperature')" :hint="t('studio.creature.identity.temperatureHint')">
      <KInput :model-value="temperatureValue" type="number" :placeholder="t('studio.creature.identity.temperatureDefault')" @update:model-value="onTemperature($event)" />
    </KField>
    <KField v-if="shows('maxMessages')" :label="t('studio.creature.identity.maxMessages')">
      <KInput :model-value="String(config.max_messages ?? '')" type="number" :placeholder="t('studio.creature.identity.maxMessagesPlaceholder')" @update:model-value="onMaxMessages($event)" />
    </KField>
    <KField v-if="shows('baseConfig')" :label="t('studio.creature.identity.baseConfig')">
      <KInput :model-value="config.base_config || ''" :placeholder="t('studio.creature.identity.noBase')" @update:model-value="$emit('patch', 'base_config', $event || null)" />
    </KField>
    <KField v-if="shows('version')" :label="t('studio.creature.identity.version')">
      <KInput :model-value="config.version || ''" @update:model-value="$emit('patch', 'version', $event)" />
    </KField>
  </div>
</template>

<script setup>
import { computed } from "vue"

import KField from "@/features/studio/common/KField.vue"
import KInput from "@/features/studio/common/KInput.vue"
import KSelect from "@/features/studio/common/KSelect.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** How the creature calls its model, and what it is built on. Settings of the model call are read from `controller.*`, else from the top of the config. */
const { t } = useI18n()

const props = defineProps({
  config: { type: Object, default: () => ({}) },
  /** Only these of its fields. */
  only: { type: Array, default: null },
})
const emit = defineEmits(["patch"])

const shows = (field) => !props.only || props.only.includes(field)

const options = (values) => computed(() => [{ value: "", label: t("studio.creature.identity.inheritDefault") }, ...values.map((value) => ({ value, label: value }))])
const reasoningOptions = options(["none", "minimal", "low", "medium", "high", "xhigh"])
const toolFormatOptions = options(["native", "bracket", "xml"])

const controller = computed(() => props.config.controller || {})
const reasoningValue = computed(() => controller.value.reasoning_effort ?? props.config.reasoning_effort ?? "")
const toolFormatValue = computed(() => {
  const v = controller.value.tool_format ?? props.config.tool_format
  return typeof v === "string" ? v : ""
})
const temperatureValue = computed(() => String(controller.value.temperature ?? props.config.temperature ?? ""))

function patchController(key, value) {
  emit("patch", `controller.${key}`, value === "" ? undefined : value)
}

function onTemperature(v) {
  const n = Number(v)
  patchController("temperature", v === "" || !Number.isFinite(n) ? undefined : n)
}

function onMaxMessages(v) {
  const n = Math.max(0, Math.floor(Number(v)))
  emit("patch", "max_messages", v === "" || !Number.isFinite(n) ? undefined : n)
}
</script>
