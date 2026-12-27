<template>
  <ProviderEntry :id="backend.name" :name="nameOf(backend, t)" :state="state" :plan="plan" :note="borrowed.note.value" :items="[...items, ...extra]">
    <template v-if="ended || !backend.available" #action>
      <KButton size="sm" :data-control="`subscription.sign-in:${backend.name}`" @click="$emit('login')">{{ t(ended ? "settings.oauth.relogin" : "settings.oauth.login") }}</KButton>
    </template>
    <template v-if="backend.built_in && !ended" #usage><CodexUsage :usage="codex.usage.value" :initial="codex.initial.value" :error="codex.error.value" :stale="codex.stale.value" :stale-at="codex.staleAt.value" :redeeming-id="redeemingId" @redeem="redeem" /></template>
  </ProviderEntry>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import CodexUsage from "@/features/settings/account/CodexUsage.vue"
import { useProviderUsage } from "@/features/settings/account/providerUsage"
import { nameOf } from "@/features/settings/providers/entries/names"
import { useBorrowedLogin } from "@/features/settings/providers/entries/useBorrowedLogin"
import ProviderEntry from "@/features/settings/providers/ProviderEntry.vue"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** The ChatGPT subscription of the machine `node`: whether its login works, and what is left of it. `again` counts new logins, `extra` are further items of its menu. Emits `login` to sign in and `changed` when a login is no longer read. */
const props = defineProps({
  backend: { type: Object, required: true },
  node: { type: String, required: true },
  again: { type: Number, default: 0 },
  extra: { type: Array, default: () => [] },
})
const emit = defineEmits(["login", "changed"])

const { t } = useI18n()
const codex = useProviderUsage((node) => settingsAPI.getCodexUsage(node), { t, fallbackKey: "settings.account.codex.loadFailed" })
const borrowed = useBorrowedLogin(
  ["codex-cli"],
  () => props.node,
  () => emit("changed"),
)

const ended = computed(() => codex.usage.value?.status === "auth_expired")
const state = computed(() => {
  if (ended.value) return { kind: "ended", text: t("providers.state.ended") }
  return props.backend.available ? { kind: "ready", text: t("providers.state.ready") } : { kind: "waits", text: t("providers.state.signIn") }
})
const plan = computed(() => codex.usage.value?.snapshots?.find((one) => one.plan_type)?.plan_type || "")
const items = computed(() => [props.backend.built_in && props.backend.available && !ended.value && { id: "refresh", label: t("providers.do.refresh"), run: () => codex.refresh(props.node) }, props.backend.available && !ended.value && { id: "sign-in", label: t("settings.oauth.relogin"), run: () => emit("login") }, ...borrowed.items.value])

const redeemingId = ref("")
let gone = false
onBeforeUnmount(() => {
  gone = true
  codex.invalidate()
})
watch(
  () => [props.node, props.again, props.backend.available],
  ([node], before) => {
    if (node !== before?.[0]) codex.invalidate(node)
    if (props.backend.built_in && props.backend.available) codex.refresh(node)
  },
  { immediate: true },
)

const OUTCOMES = {
  reset: ["success", "settings.account.resetRedeemed"],
  nothingToReset: ["info", "settings.account.resetNothing"],
  noCredit: ["warning", "settings.account.resetNoCredit"],
  alreadyRedeemed: ["info", "settings.account.resetAlready"],
}
async function redeem(credit) {
  if (!credit?.id || redeemingId.value) return
  const { node } = props
  const elsewhere = () => gone || props.node !== node
  redeemingId.value = credit.id
  try {
    const { outcome } = await settingsAPI.codexResetConsume({ idempotencyKey: `reset-${credit.id}`, creditId: credit.id }, node)
    if (elsewhere()) return
    const [kind, words] = OUTCOMES[outcome] || ["info", ""]
    ElMessage[kind](words ? t(words) : String(outcome || ""))
    await codex.refresh(node)
  } catch {
    if (!elsewhere()) ElMessage.error(t("settings.account.resetFailed"))
  } finally {
    redeemingId.value = ""
  }
}
</script>
