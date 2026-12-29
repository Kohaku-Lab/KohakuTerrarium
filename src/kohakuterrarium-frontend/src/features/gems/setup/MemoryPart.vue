<template>
  <SettingsGroup data-test="gem-memory">
    <SettingsRow :title="t('gems.setup.remembers')" :hint="t('gems.setup.remembersHint')" :status="status" inline>
      <el-switch v-model="draft.settings.remembers" :aria-label="t('gems.setup.remembers')" data-test="gem-remembers" />
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { gemsAPI } from "@/state/gems/api"

/** Whether a Gems remembers earlier things, with which model, and the package that is still to come for it. */
const props = defineProps({
  // "ready", "missing" or "old": how far that package is.
  memory: { type: String, required: true },
  // The Gem that has it; without one it is for a new one.
  gem: { type: String, default: "" },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
const auth = useAuthStore()
const needs = computed(() => {
  if (props.memory === "ready") return ""
  if (props.memory === "old") return t("gems.setup.remembersOld")
  return t(auth.mayChangeHost ? "gems.setup.remembersInstalls" : "gems.setup.remembersAdmin")
})

const beside = ref(null)
const nameOf = useModelNames()
watch(
  () => draft.value.settings.remembers && [draft.value.model || ""],
  async (asked) => {
    if (!asked) return
    const [model] = asked
    const answer = await gemsAPI.memoryModel({ model, gem: props.gem }).catch(() => null)
    if (model === (draft.value.model || "")) beside.value = answer
  },
  { immediate: true },
)
const WHICH = { small: "gems.setup.remembersWith", chosen: "gems.setup.remembersChosen", own: "gems.setup.remembersWithOwn" }
const which = computed(() => {
  if (!draft.value.settings.remembers || !beside.value?.model) return ""
  return t(WHICH[beside.value.why], { model: nameOf(beside.value.model) })
})
const status = computed(() => [needs.value, which.value].filter(Boolean).join(needs.value.endsWith("。") ? "" : " "))
</script>
