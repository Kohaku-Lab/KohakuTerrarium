<template>
  <SettingsRow :title="name" :hint="description" :status="trouble" tone="error" inline>
    <el-switch :model-value="reg.enabled" :disabled="reg.conflict" :aria-label="name" :data-test="`drive-kind-${reg.name}`" @change="$emit('toggle', $event)" />
  </SettingsRow>
  <template v-if="reg.enabled">
    <SettingsRow :title="t('driveSettings.wake')" :hint="t('driveSettings.wake.hint')" class="!pl-8" inline>
      <el-switch :model-value="reg.unconditional_wake" :aria-label="`${name}: ${t('driveSettings.wake')}`" :data-test="`drive-wake-${reg.name}`" @change="$emit('update-wake', $event)" />
    </SettingsRow>
    <SettingsRow v-for="field in fields" :key="field.key" :title="field.key" :hint="field.description" class="!pl-8" :inline="field.type === 'boolean'">
      <el-switch v-if="field.type === 'boolean'" :model-value="valueOf(field)" :aria-label="field.key" @change="$emit('update-option', field.key, $event)" />
      <el-select v-else-if="field.type === 'enum'" :model-value="valueOf(field)" size="small" class="!w-56" :aria-label="field.key" @change="$emit('update-option', field.key, $event)">
        <el-option v-for="option in field.enum" :key="option" :value="option" :label="String(option)" />
      </el-select>
      <NumberInput v-else-if="['number', 'integer'].includes(field.type)" :model-value="valueOf(field)" size="small" controls-position="right" :aria-label="field.key" @change="$emit('update-option', field.key, $event)" />
      <input v-else :value="valueOf(field)" type="text" class="input-field !w-56 !max-w-full" :aria-label="field.key" @change="$emit('update-option', field.key, $event.target.value)" />
    </SettingsRow>
  </template>
</template>

<script setup>
import { computed } from "vue"

import NumberInput from "@/design/form/NumberInput.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** The rows of one kind of Drives: its switch, and while it is on when it starts and the options it describes. */
const props = defineProps({ reg: { type: Object, required: true } })
defineEmits(["toggle", "update-wake", "update-option"])

const { t, driveRegistrationDescription } = useI18n()
const KNOWN = ["goal", "generic"]
const name = computed(() => (KNOWN.includes(props.reg.name) ? t(`driveSettings.kind.${props.reg.name}`) : props.reg.name))
const description = computed(() => {
  const said = driveRegistrationDescription(props.reg.kind, props.reg.description || "")
  return props.reg.package ? [said, props.reg.package].filter(Boolean).join(" · ") : said
})
const trouble = computed(() => {
  if (props.reg.conflict) return props.reg.conflict_reason || t("driveSettings.twice")
  return props.reg.displayState === "load-error" ? t("driveSettings.loadFailed", { error: props.reg.error || "?" }) : ""
})

/** The options, from a flat `{key: {type, enum, description}}` or the `properties` of a JSON schema. */
const fields = computed(() => {
  const schema = props.reg.option_schema
  if (!schema || typeof schema !== "object") return []
  const properties = schema.properties && typeof schema.properties === "object" ? schema.properties : schema
  return Object.entries(properties).map(([key, described]) => {
    const spec = described || {}
    const known = Array.isArray(spec.enum) ? spec.enum : null
    return { key, type: known ? "enum" : spec.type || "string", enum: known, description: spec.description || "", default: spec.default }
  })
})

const valueOf = (field) => props.reg.options[field.key] ?? field.default ?? props.reg.option_defaults?.[field.key] ?? (field.type === "boolean" ? false : "")
</script>
