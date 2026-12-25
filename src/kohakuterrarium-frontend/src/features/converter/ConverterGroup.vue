<template>
  <SettingsGroup v-if="value" data-place="computer-media" :title="t('converter.title')" :description="t('converter.hint')">
    <SettingsRow :title="t('converter.row')" :status="text" :tone="tone" data-test="converter">
      <KButton v-if="value.has_fetched && !going" size="sm" variant="ghost" :disabled="busy" data-action="remove" @click="converter.remove(node)">{{ t("converter.remove") }}</KButton>
      <KButton v-if="offer" size="sm" :variant="ready ? 'secondary' : 'primary'" :disabled="busy" data-action="set-up" @click="converter.setUp(node)">{{ offer }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { progressText, useConverterStore } from "@/features/converter/converterStore"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** What opens sounds and videos on one node: what is used now, downloading it, deleting it. */
const props = defineProps({ node: { type: String, required: true } })

const { t } = useI18n()
const converter = useConverterStore()

const value = computed(() => converter.of(props.node).value)
const busy = computed(() => converter.of(props.node).busy)
const ready = computed(() => value.value.status === "ready")
const going = computed(() => value.value.status === "setting_up")
const failed = computed(() => converter.of(props.node).error || (value.value.fault && t("converter.failed", { detail: value.value.fault })))

const text = computed(() => {
  if (going.value) return progressText(value.value, t)
  if (failed.value) return failed.value
  if (value.value.status === "not_here") return t("converter.notHere")
  if (!ready.value) return t("converter.none")
  const now = t(`converter.uses.${value.value.uses}`, { program: value.value.program })
  return value.value.newer ? `${now} ${t("converter.newer")}` : now
})
const tone = computed(() => {
  if (failed.value && !going.value) return "error"
  return ready.value ? "ok" : "muted"
})

const offer = computed(() => {
  if (going.value || value.value.status === "not_here") return ""
  if (value.value.fault) return t("converter.goOn")
  if (value.value.newer) return t("converter.update")
  return ready.value ? "" : t("converter.get", { size: value.value.size_mb })
})

const look = () => converter.look(props.node)
watch(() => props.node, look, { immediate: true })
useServerChanged(["settings"], () => busy.value || look())
defineExpose({ look })
</script>
