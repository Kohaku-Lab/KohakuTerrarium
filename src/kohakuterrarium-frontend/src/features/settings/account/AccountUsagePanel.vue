<template>
  <div class="flex flex-col gap-6 empty:hidden">
    <CodexUsageCard v-if="codexShown" :usage="codex.usage.value" :loading="codex.loading.value" :initial="codex.initial.value" :error="codex.error.value" :stale="codex.stale.value" :stale-at="codex.staleAt.value" :redeeming-id="redeemingId" @login="emit('login')" @refresh="codex.refresh(props.node)" @redeem="redeemResetCredit" />
    <GrokUsageCard v-if="grokShown" :usage="grok.usage.value" :loading="grok.loading.value" :initial="grok.initial.value" :error="grok.error.value" :stale="grok.stale.value" :stale-at="grok.staleAt.value" @refresh="grok.refresh(props.node)" />
  </div>
</template>

<script setup>
import { onUnmounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

import CodexUsageCard from "./CodexUsageCard.vue"
import GrokUsageCard from "./GrokUsageCard.vue"
import { useProviderUsage } from "./providerUsage"

const props = defineProps({
  node: { type: String, default: "_host" },
  active: { type: Boolean, default: false },
})

const emit = defineEmits(["login"])

const { t } = useI18n()
const codex = useProviderUsage((node) => settingsAPI.getCodexUsage(node), {
  t,
  fallbackKey: "settings.account.codex.loadFailed",
})
const grok = useProviderUsage((node) => settingsAPI.getGrokUsage(node), {
  t,
  fallbackKey: "settings.account.grok.loadFailed",
})

/** Whether there is something to say of a subscription: it is signed in, or its usage could not be read. While it is asked again, that stays. */
function useShown({ usage, error, loading }) {
  const shown = ref(false)
  watch(
    [usage, error, loading],
    () => {
      if (loading.value) return
      shown.value = Boolean(error.value || (usage.value && !["not_logged_in", "unsupported"].includes(usage.value.status)))
    },
    { immediate: true },
  )
  return shown
}
const codexShown = useShown(codex)
const grokShown = useShown(grok)

const redeemingId = ref("")
let redeemGeneration = 0

function invalidate(node) {
  redeemGeneration += 1
  redeemingId.value = ""
  codex.invalidate(node)
  grok.invalidate(node)
}

function load(node) {
  codex.refresh(node)
  grok.refresh(node)
}

watch(
  () => [props.node, props.active],
  ([node, active], previous) => {
    if (!previous || node !== previous[0]) invalidate(node)
    if (active) load(node)
  },
  { immediate: true },
)

onUnmounted(() => {
  invalidate(props.node)
})

async function redeemResetCredit(credit) {
  if (!credit?.id || redeemingId.value) return
  const requestNode = props.node
  const requestGeneration = redeemGeneration
  redeemingId.value = credit.id
  try {
    const res = await settingsAPI.codexResetConsume({ idempotencyKey: `reset-${credit.id}`, creditId: credit.id }, requestNode)
    if (requestGeneration !== redeemGeneration || props.node !== requestNode) return
    switch (res?.outcome) {
      case "reset":
        ElMessage.success(t("settings.account.resetRedeemed"))
        break
      case "nothingToReset":
        ElMessage.info(t("settings.account.resetNothing"))
        break
      case "noCredit":
        ElMessage.warning(t("settings.account.resetNoCredit"))
        break
      case "alreadyRedeemed":
        ElMessage.info(t("settings.account.resetAlready"))
        break
      default:
        ElMessage.info(String(res?.outcome || ""))
    }
    await codex.refresh(requestNode)
  } catch {
    if (requestGeneration !== redeemGeneration || props.node !== requestNode) return
    ElMessage.error(t("settings.account.resetFailed"))
  } finally {
    if (requestGeneration === redeemGeneration) redeemingId.value = ""
  }
}
</script>
