<template>
  <ProviderEntry :id="backend.name" :name="nameOf(backend, t)" :state="state" :note="note" :items="[...items, ...extra]">
    <template v-if="ended" #action>
      <KButton size="sm" data-test="grok-check" @click="load">{{ t("providers.do.check") }}</KButton>
    </template>
    <p v-if="ended" class="m-0 kt-text-caption text-warm-500">{{ t("settings.account.grok.authExpired") }}</p>
    <template v-if="!ended" #usage><GrokUsage :usage="grok.usage.value" :initial="grok.initial.value" :error="grok.error.value" :stale="grok.stale.value" :stale-at="grok.staleAt.value" /></template>
  </ProviderEntry>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import GrokUsage from "@/features/settings/account/GrokUsage.vue"
import { useProviderUsage } from "@/features/settings/account/providerUsage"
import { nameOf } from "@/features/settings/providers/entries/names"
import { useBorrowedLogin } from "@/features/settings/providers/entries/useBorrowedLogin"
import ProviderEntry from "@/features/settings/providers/ProviderEntry.vue"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** The Grok subscription of the machine `node`, whose login is that of the Grok CLI or of OpenCode. `extra` are further items of its menu. Emits `changed` when it is no longer read. */
const props = defineProps({
  backend: { type: Object, required: true },
  node: { type: String, required: true },
  extra: { type: Array, default: () => [] },
})
const emit = defineEmits(["changed"])

const NAMES = { "grok-cli": "Grok CLI", opencode: "OpenCode" }
const { t } = useI18n()
const grok = useProviderUsage((node) => settingsAPI.getGrokUsage(node), { t, fallbackKey: "settings.account.grok.loadFailed" })
const borrowed = useBorrowedLogin(
  ["grok-cli", "opencode"],
  () => props.node,
  () => emit("changed"),
)
const status = ref(null)

/** The Grok CLI renews its login itself at the next use, OpenCode's one has to be made again. */
const over = computed(() => {
  const { authenticated, expires_at: until, source } = status.value || {}
  return Boolean(authenticated && source !== "grok-cli" && until != null && until <= Date.now() / 1000 + 30)
})
const ended = computed(() => over.value || grok.usage.value?.status === "auth_expired")
const state = computed(() => (ended.value ? { kind: "ended", text: t("providers.state.ended") } : { kind: "ready", text: t("providers.state.ready") }))
const note = computed(() => (NAMES[status.value?.source] ? t("settings.oauth.borrowed", { source: NAMES[status.value.source] }) : ""))
const items = computed(() => [!ended.value && { id: "refresh", label: t("providers.do.refresh"), run: load }, ...borrowed.items.value])

let asked = 0
async function load() {
  const mine = ++asked
  const { node } = props
  grok.refresh(node)
  const found = await settingsAPI.getGrokStatus(node).catch(() => null)
  if (mine === asked) status.value = found
}
watch(
  () => props.node,
  (node) => {
    status.value = null
    grok.invalidate(node)
    load()
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  asked++
  grok.invalidate()
})
</script>
