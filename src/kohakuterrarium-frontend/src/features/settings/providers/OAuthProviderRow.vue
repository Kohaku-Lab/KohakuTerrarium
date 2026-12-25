<template>
  <ProviderRow :name="displayName" :identifier="backend.name" :status="t(`settings.oauth.${state}`)" :tone="tone" :subtitle="source">
    <p v-if="detail" class="mt-1 kt-text-caption" :class="error ? 'text-coral-shadow dark:text-coral-light' : 'text-warm-500'" :role="error ? 'alert' : undefined">{{ detail }}</p>
    <template #actions>
      <el-button v-if="kind === 'codex'" :data-control="`subscription.sign-in:${backend.name}`" size="small" :type="backend.available ? 'default' : 'primary'" @click="$emit('login')">{{ t(backend.available ? "settings.oauth.relogin" : "settings.oauth.login") }}</el-button>
      <el-button v-else size="small" :loading="busy" @click="load">{{ t("settings.oauth.check") }}</el-button>
      <slot name="actions" />
    </template>
  </ProviderRow>
</template>
<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { providerName } from "@/features/models/inventory/providerName"
import ProviderRow from "./ProviderRow.vue"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
const props = defineProps({ backend: { type: Object, required: true }, node: { type: String, default: "_host" } })
defineEmits(["login"])
const { t } = useI18n()
const kind = computed(() => props.backend.backend_type)
const displayName = computed(() => providerName(props.backend.built_in === false ? props.backend.name : kind.value, props.backend.built_in !== false))
const busy = ref(false)
const status = ref(null)
const error = ref("")
let generation = 0
const state = computed(() => {
  if (kind.value === "codex") return props.backend.available ? "configured" : "missing"
  if (busy.value) return "checking"
  if (error.value || !status.value) return "failed"
  if (!status.value.authenticated) return "missing"
  if (status.value.expires_at != null && status.value.expires_at <= Date.now() / 1000 + 30) return status.value.source === "grok-cli" ? "pending" : "expired"
  return "ready"
})
const tone = computed(() => (["ready", "configured"].includes(state.value) ? "success" : ["pending", "expired"].includes(state.value) ? "warning" : state.value === "failed" ? "danger" : "info"))
const source = computed(() => {
  if (kind.value === "codex") return "ChatGPT OAuth"
  return status.value?.source ? t("settings.oauth.borrowed", { source: status.value.source === "grok-cli" ? "Grok CLI" : "OpenCode" }) : t("settings.grok.hint")
})
const detail = computed(() => {
  if (error.value) return error.value
  if (state.value === "pending") return t("settings.oauth.autoRefresh")
  if (kind.value === "grok-subscription" && state.value === "missing") return t("settings.oauth.grokLogin")
  if (kind.value === "grok-subscription" && state.value === "expired") return t("settings.oauth.grokLogin")
  return ""
})
async function load() {
  status.value = null
  error.value = ""
  busy.value = false
  await look()
}
async function look() {
  const current = ++generation
  if (kind.value === "codex") return
  busy.value = !status.value
  try {
    const result = await settingsAPI.getGrokStatus(props.node)
    if (current !== generation) return
    status.value = result
    error.value = ""
  } catch (failure) {
    if (current === generation) error.value = t(failure.response?.status === 403 || failure.response?.headers?.["x-auth-required"] === "admin" ? "settings.oauth.adminRequired" : "settings.oauth.checkFailed")
  } finally {
    if (current === generation) busy.value = false
  }
}
watch(() => [props.node, kind.value], load, { immediate: true })
useServerChanged(() => (props.node === "_host" ? ["settings"] : []), look)
onBeforeUnmount(() => {
  generation++
})
</script>
