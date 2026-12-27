<template>
  <div class="kt-v2-card p-4 flex flex-col gap-2" data-test="status-health-card">
    <div class="flex items-center gap-2">
      <span class="i-carbon-activity text-aquamarine" />
      <h3 class="kt-text-body font-semibold text-warm-700 dark:text-warm-200">{{ t("status.health") }}</h3>
    </div>
    <dl class="flex flex-col gap-1.5 kt-text-caption">
      <div class="flex justify-between gap-3">
        <dt class="text-warm-400">{{ t("status.connection") }}</dt>
        <dd class="flex items-center gap-1.5 justify-end">
          <span class="w-1.5 h-1.5 rounded-full" :class="connectionDot" />
          <span class="font-mono text-warm-700 dark:text-warm-300">{{ connection }}</span>
        </dd>
      </div>
      <div class="flex justify-between gap-3">
        <dt class="text-warm-400">{{ t("status.recovering") }}</dt>
        <dd class="font-mono text-right" :class="recovering ? 'text-amber' : 'text-warm-500'">{{ recovering }}</dd>
      </div>
      <div class="flex justify-between gap-3">
        <dt class="text-warm-400">{{ t("status.stoppedAgents") }}</dt>
        <dd class="font-mono text-right" :class="stopped ? 'text-coral' : 'text-warm-500'">{{ pending ? "–" : stopped }}</dd>
      </div>
      <div class="flex justify-between gap-3">
        <dt class="text-warm-400">{{ t("status.runningJobs") }}</dt>
        <dd class="font-mono text-right text-warm-700 dark:text-warm-300">{{ pending ? "–" : jobs }}</dd>
      </div>
      <div class="flex justify-between gap-3">
        <dt class="text-warm-400">{{ t("status.unread") }}</dt>
        <dd class="font-mono text-right" :class="unread ? 'text-amber' : 'text-warm-500'">{{ unread }}</dd>
      </div>
    </dl>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useSessionV2 } from "@/features/session/model/sessionContext"
import { creatureStatus, rosterPending } from "@/state/sessions/members/creatures"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useI18n } from "@/platform/i18n/i18n"

/** Connection and trouble counters: recovering models, stopped agents, running jobs, unread. */
const ctx = useSessionV2()
const t = useV2T()
const { t: appT } = useI18n()
const chat = ctx.chat

const connectionDot = computed(() => {
  if (chat.wsStatus === "open" || chat.wsStatus === "connected") return "bg-aquamarine"
  if (chat.wsStatus === "reconnecting" || chat.wsStatus === "connecting") return "bg-amber"
  return "bg-coral"
})
const connection = computed(() => (chat.wsStatus ? appT(`graph.ws.${chat.wsStatus}`) : "—"))
const recovering = computed(() => Object.values(chat.modelRecoveryByTab || {}).filter((s) => s?.phase && s.phase !== "mcp").length)
const pending = computed(() => rosterPending(ctx.instance.value))
const stopped = computed(() => (ctx.instance.value?.creatures || []).filter((c) => creatureStatus(c) === "stopped").length)
const jobs = computed(() => Object.keys(chat.runningJobs || {}).length)
const unread = computed(() => Object.values(chat.unreadCounts || {}).reduce((sum, n) => sum + (n || 0), 0))
</script>
