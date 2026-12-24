<template>
  <header class="px-4 py-2 border-b border-warm-200 dark:border-warm-700 bg-warm-50 dark:bg-warm-950">
    <div class="flex items-center gap-2 kt-text-body">
      <span class="w-2 h-2 rounded-full" :class="statusColor" />
      <span class="font-medium text-warm-800 dark:text-warm-200">{{ name }}</span>
      <span class="text-warm-500">·</span>
      <template v-if="kind"
        ><span class="text-warm-500">{{ kind }}</span
        ><span class="text-warm-500">·</span></template
      >
      <span class="text-warm-600 dark:text-warm-400" data-test="watch-status">{{ statusLabel }}</span>
    </div>
    <div class="flex items-center gap-3 kt-text-caption text-warm-500 mt-1">
      <span v-if="model" :title="model">{{ nameOfModel(model) }}</span>
      <span v-if="contextPercent > 0">{{ t("shell.watch.context", { n: contextPercent }) }}</span>
      <span v-if="tokenCount > 0">{{ t("shell.watch.tokens", { n: tokenCount.toLocaleString() }) }}</span>
      <span v-if="tokenCount > 0" :title="costTitle" data-test="watch-cost">{{ costWords.main.text }}</span>
      <span v-if="jobCount > 0" :title="jobTitle">{{ t("shell.watch.jobs", { n: jobCount }) }}</span>
      <span v-if="age">{{ age }}</span>
    </div>
  </header>
</template>

<script setup>
import { computed } from "vue"

import { useMachineTexts } from "@/features/cluster/away/useMachineTexts"
import { useSessionMachine } from "@/features/cluster/away/useSessionMachine"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { percentOf } from "@/features/session/model/status/statusModel"
import { useNow } from "@/platform/time/useNow"
import { useSessionTitle } from "@/features/shell/store/useSessionTitle"
import { useChatStore } from "@/features/chat/store/chat"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { useStatusStore } from "@/features/session/store/status"
import { costIn } from "@/platform/cost/cost"
import { useCostWords } from "@/platform/cost/costWords"
import { useI18n } from "@/platform/i18n/i18n"

const nameOfModel = useModelNames()
const props = defineProps({
  target: { type: String, required: true },
  instance: { type: Object, default: null },
  // Session name the embedded viewer is scoped by — the header reads its
  // session-detail summary so its token total is the SAME backend
  // graph total the Cost/Overview tabs show. Defaults to the instance's
  // session id / target so the header still resolves standalone.
  sessionName: { type: String, default: "" },
})

const { t, statusLabel: statusWord } = useI18n()
const status = useStatusStore()
const chat = useChatStore()
// Prefer the backend graph total (all creatures + their sub-agents) from
// the same scoped session-detail summary the embedded Cost tab uses, so a
// hard refresh that only restored one creature's live usage into the chat
// store can't leave the header undercounting. Fall back to the live chat
// total until the first summary poll lands.
const detail = useSessionDetailStore(props.sessionName || props.instance?.session_id || props.target)
const tokenCount = computed(() => {
  const used = detail.summary?.totals?.tokens
  if (used) return (Number(used.prompt) || 0) + (Number(used.completion) || 0)
  return chat.sessionTokenTotals.prompt + chat.sessionTokenTotals.completion
})
const jobTitle = computed(() => status.runningJobs.map((j) => j.name).join(", "))

const { name } = useSessionTitle({ target: () => props.target, given: () => [props.instance?.config_name] })
// Nothing is said of the kind of a session that is not known, such as one of a machine that is away.
const kind = computed(() => props.instance?.type && t(props.instance.type === "terrarium" ? "common.terrarium" : "common.agent"))
const { awayShort } = useMachineTexts()
const { machine } = useSessionMachine(
  () => props.target,
  () => props.instance,
  () => !props.instance,
)
const statusLabel = computed(() => (machine.value && !machine.value.silent ? `${machine.value.nodeId} · ${awayShort(machine.value)}` : statusWord(props.instance?.status ?? "unknown")))
const statusColor = computed(
  () =>
    ({
      running: "bg-aquamarine",
      paused: "bg-amber",
      stopped: "bg-warm-400",
      errored: "bg-coral",
    })[props.instance?.status] ?? "bg-warm-400",
)

// The creature tab the header describes: the target when it is a creature
// tab, else the chat's active tab.
const creatureTab = computed(() => (props.target && (chat.modelByTab[props.target] || chat.tokenUsage[props.target]) ? props.target : chat.activeTab))
const creatureInfo = computed(() => (creatureTab.value && chat.modelByTab[creatureTab.value]) || {})

const model = computed(() => creatureInfo.value.llmName || creatureInfo.value.model || chat.sessionInfo.llmName || chat.sessionInfo.model || props.instance?.llm_name || props.instance?.model || "")

const contextPercent = computed(() => {
  const own = creatureInfo.value
  const limit = own.contextLimit || own.maxContext || chat.sessionInfo.contextLimit || chat.sessionInfo.maxContext || props.instance?.max_context || 0
  return percentOf(chat.tokenUsage[creatureTab.value]?.lastPrompt || 0, limit)
})

const wordsOf = useCostWords()
const costWords = computed(() => {
  const totals = detail.summary?.totals
  const cost = totals?.tokens ? costIn(totals, tokenCount.value) : chat.sessionTokenTotals.cost
  return wordsOf(cost, 4)
})
const costTitle = computed(() => costWords.value.notes.map((note) => note.text).join(" · ") || undefined)

const jobCount = computed(() => status.runningJobs.length)

const now = useNow(5000)
const age = computed(() => {
  const start = props.instance?.created_at ? new Date(props.instance.created_at).getTime() : null
  if (!start) return ""
  const sec = Math.floor((now.value - start) / 1000)
  if (sec < 60) return `${sec}s ago`
  const m = Math.floor(sec / 60)
  if (m < 60) return `${m}m ago`
  const h = Math.floor(m / 60)
  return `${h}h ${m % 60}m ago`
})
</script>
