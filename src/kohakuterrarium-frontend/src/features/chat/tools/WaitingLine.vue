<template>
  <div v-if="still ? stood : text" class="flex items-center gap-2 min-w-0 kt-text-caption" :class="!text ? 'invisible' : waits ? 'text-amber-shadow dark:text-amber-light' : 'text-warm-500 dark:text-warm-400'" data-testid="tool-waiting">
    <span class="min-w-0 flex-1" :class="{ truncate: waits }" :title="text">{{ text || "\u00a0" }}</span>
    <span v-if="failed" class="shrink-0 max-w-[50%] truncate text-coral" role="alert" :title="failed">{{ failed }}</span>
    <button v-if="holder" type="button" class="kt-tap-around shrink-0 px-2 rounded bg-coral/10 text-coral-shadow dark:text-coral-light hover:bg-coral/20 disabled:opacity-50" :class="isCompact ? 'h-7 px-3' : 'h-6 [@media(pointer:coarse)]:h-7 [@media(pointer:coarse)]:px-3'" :disabled="holder.cancelling" :title="t('chat.call.stopHolder', { name: holder.name })" data-testid="tool-waiting-stop" @click.stop="stop">{{ t("chat.call.stopIt") }}</button>
  </div>
</template>

<script setup>
import { computed, inject, ref, watch } from "vue"

import { useDensity } from "@/platform/device/useDensity"
import { useChatStore } from "@/features/chat/store/chat"
import { terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { waitingText, waitsForAnswer } from "@/features/chat/tools/jobWaiting"
import { silenceOf, silenceText } from "@/features/chat/tools/silence"
import { SETTLE_MS } from "@/state/waiting/useSettledTap"

/** What the call `jobId` waits for, or that the service of a sub-agent has not begun to answer, with a button that stops that other job, or the call itself when it waits for the user. A question that holds the other job has its own answers. While `still` the line neither comes nor goes. */
const props = defineProps({ jobId: { type: String, required: true }, still: { type: Boolean, default: false } })

const chat = inject("chatStore", null) || useChatStore()
const { t } = useI18n()
const { isCompact } = useDensity()
const failed = ref("")

const job = computed(() => chat.runningJobs[props.jobId])
const asked = computed(() => waitsForAnswer(chat, job.value))
const waits = computed(() => waitingText(job.value, t, asked.value))
// `_jobTick` is the chat store's 1 s clock while jobs run.
const text = computed(() => waits.value || (void chat._jobTick, silenceText(silenceOf(chat, job.value?.tab, props.jobId), t)))
const holderId = computed(() => (job.value?.waitingFor?.id === "user" ? props.jobId : job.value?.waitingFor?.id))
// The VS Code view has no way to stop a single job.
const holder = computed(() => !asked.value && terrariumAPI.stopCreatureTask && chat.runningJobs[holderId.value])

const stood = ref(false)
watch([() => props.still, text], ([still, now]) => still || (stood.value = !!now), { immediate: true })

// A press meant for the job that stood here a moment ago stops no other.
let changedAt = 0
let last = holderId.value
watch(holderId, (now) => {
  if (!now) return
  if (last && now !== last) changedAt = Date.now()
  last = now
})

async function stop() {
  if (Date.now() - changedAt < SETTLE_MS) return
  failed.value = ""
  try {
    await chat.stopTask(holderId.value)
  } catch (error) {
    failed.value = apiErrorDetail(error)
  }
}
</script>
