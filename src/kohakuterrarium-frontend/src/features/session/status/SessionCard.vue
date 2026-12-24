<template>
  <div class="kt-v2-card p-4 flex flex-col gap-2" data-test="status-session-card">
    <div class="flex items-center gap-2">
      <span class="i-carbon-information text-warm-500" />
      <h3 class="kt-text-body font-semibold text-warm-700 dark:text-warm-200">{{ t("status.session") }}</h3>
      <span class="flex-1" />
      <span class="kt-text-caption px-2 py-0.5 rounded-full" :class="instance?.status === 'running' ? 'bg-aquamarine/10 text-aquamarine-shadow dark:text-aquamarine-light' : 'bg-warm-100 dark:bg-warm-800 text-warm-500'">{{ instance?.status ? statusLabel(instance.status) : "—" }}</span>
    </div>
    <dl class="grid grid-cols-[6.5rem_1fr] gap-x-3 gap-y-1.5 kt-text-caption">
      <dt class="text-warm-400">{{ t("status.uptime") }}</dt>
      <dd class="font-mono text-warm-700 dark:text-warm-300">{{ uptime }}</dd>
      <dt class="text-warm-400">{{ t("status.site") }}</dt>
      <dd class="flex items-center gap-1 min-w-0"><SiteChip :node-id="homeNode" always-show /></dd>
      <dt class="text-warm-400">{{ t("status.model") }}</dt>
      <dd class="font-mono text-iolite dark:text-iolite-light truncate" :title="model">{{ modelName || "—" }}</dd>
      <dt class="text-warm-400">{{ t("status.provider") }}</dt>
      <dd class="text-warm-700 dark:text-warm-300 truncate">{{ provider || "—" }}</dd>
      <dt class="text-warm-400">{{ t("status.sessionId") }}</dt>
      <dd class="flex items-center gap-1 min-w-0">
        <span class="font-mono kt-text-caption text-warm-500 truncate" :title="sessionLabel">{{ sessionLabel }}</span>
        <button v-if="sessionLabel !== '—'" type="button" class="w-6 h-6 -my-1 shrink-0 rounded flex items-center justify-center text-warm-400 hover:text-iolite hover:bg-iolite/10" :title="copied ? t('status.copied') : t('status.copyId')" :aria-label="t('status.copyId')" data-test="status-copy-id" @click="copyId"><span :class="copied ? 'i-carbon-checkmark text-aquamarine' : 'i-carbon-copy'" /></button>
      </dd>
    </dl>
  </div>
</template>

<script setup>
import { computed, onActivated, onBeforeUnmount, onDeactivated, ref } from "vue"

import SiteChip from "@/features/cluster/SiteChip.vue"
import { savedSessionName } from "@/features/session/model/savedSession"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { formatUptime } from "@/features/session/model/status/statusModel"
import { useV2T } from "@/features/session/model/v2Strings"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"
import { copyText } from "@/platform/clipboard/clipboardMedia"
import { useI18n } from "@/platform/i18n/i18n"

/** The session at a glance: state, uptime, site, the session's (primary) model and provider, and its id, to copy. */
const ctx = useSessionV2()
const t = useV2T()
const { statusLabel } = useI18n()
const instance = computed(() => ctx.instance.value)
const chat = ctx.chat

const now = ref(Date.now())
const ticker = createVisibilityInterval(() => {
  now.value = Date.now()
}, 30_000)
onActivated(() => {
  now.value = Date.now()
  ticker.start()
})
onDeactivated(() => ticker.stop())
onBeforeUnmount(() => ticker.stop())

const uptime = computed(() => (instance.value?.status === "away" ? "—" : formatUptime(instance.value?.created_at, now.value)))
const homeNode = computed(() => chat.sessionInfo?.homeNode || instance.value?.home_node || "_host")
const model = computed(() => chat.sessionInfo?.llmName || chat.sessionInfo?.model || instance.value?.llm_name || instance.value?.model || "")
const provider = computed(() => {
  const base = model.value.split("@", 1)[0]
  return base.includes("/") ? base.slice(0, base.indexOf("/")) : instance.value?.provider || ""
})
const modelName = computed(() => {
  const base = model.value
  return base.includes("/") ? base.slice(base.indexOf("/") + 1) : base
})
const sessionLabel = computed(() => savedSessionName(ctx) || "—")

const COPIED_MS = 2000
const copied = ref(false)
let copiedTimer = 0
async function copyId() {
  await copyText(sessionLabel.value)
  copied.value = true
  clearTimeout(copiedTimer)
  copiedTimer = setTimeout(() => (copied.value = false), COPIED_MS)
}
onBeforeUnmount(() => clearTimeout(copiedTimer))
</script>
