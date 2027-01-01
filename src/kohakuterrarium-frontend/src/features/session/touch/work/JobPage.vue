<template>
  <TouchPage :title="title" :sub="sub" :scroll="false" test-id="job-page" @back="$emit('back')">
    <p v-if="!job" class="px-4 py-6 text-sm text-warm-600 dark:text-warm-400">{{ t("touch.jobs.gone") }}</p>
    <p v-if="job?.sub && job.state === 'error' && output" class="shrink-0 max-h-[30%] overflow-y-auto mx-4 mt-3 px-3 py-2 rounded-xl bg-coral/10 text-sm text-warm-800 dark:text-warm-100 whitespace-pre-wrap break-words" data-test="job-error">{{ output }}</p>
    <WaitingLine v-if="job?.state === 'running'" :job-id="job.id" class="shrink-0 px-4 pt-2 text-[13px]" />
    <SubagentSide v-if="job?.sub" bare class="flex-1 min-h-0" :payload="{ parent: ownerOf(job), jobId: job.id, name: job.name, live: true }" />
    <div v-else-if="job" class="flex-1 min-h-0 overflow-y-auto overscroll-contain px-4 py-3" data-test="job-body">
      <template v-if="job.part">
        <h2 :class="HEAD">{{ t("touch.jobs.given") }}</h2>
        <pre class="kt-v2-line max-h-[40vh] overflow-y-auto overscroll-contain border rounded-xl px-3 py-2.5" :class="TEXT" data-test="job-given">{{ jobText(job.part) }}</pre>
        <h2 class="mt-4" :class="HEAD">{{ t("touch.jobs.output") }}</h2>
        <p v-if="job.state === 'running'" class="text-sm text-warm-600 dark:text-warm-400" data-test="job-pending">{{ t("touch.jobs.pending") }}</p>
        <component :is="body.component" v-else-if="body" :call="job.part" />
        <template v-else>
          <template v-for="(part, i) in media" :key="i">
            <MediaImage v-if="part.type === 'image_url'" :src="part.image_url.url" image-class="block max-w-full rounded-xl mb-2" />
            <GivenFile v-else :file="part.file" class="mb-2" />
          </template>
          <pre v-if="output || !media.length" class="rounded-xl bg-warm-100 dark:bg-warm-800/80 px-3 py-2.5" :class="TEXT" data-test="job-output">{{ output || t("touch.jobs.noOutput") }}</pre>
          <WholeButton v-if="isCut" @open="openWindow(whole.windowProps())" />
          <p v-if="job.part.resultMeta?.truncated" class="mt-1.5 text-[13px] text-amber-shadow dark:text-amber-light">{{ t("touch.jobs.cut") }}</p>
        </template>
      </template>
      <p v-else class="text-sm text-warm-600 dark:text-warm-400">{{ t("touch.jobs.notLoaded", { name: who }) }}</p>
    </div>
    <footer v-if="job" class="kt-v2-chrome kt-v2-line shrink-0 border-t px-3 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))]">
      <p v-if="error" class="pb-2 text-sm text-coral-shadow dark:text-coral-light" role="alert">{{ error }}</p>
      <div class="flex gap-2">
        <button type="button" class="kt-v2-b" :class="[BUTTON, 'border-warm-300 dark:border-warm-600 text-warm-800 dark:text-warm-100']" data-test="job-chat" @click="toChat">
          <span class="i-carbon-chat shrink-0" /><span class="truncate">{{ t("touch.jobs.toChat") }}</span>
        </button>
        <button v-if="job.state === 'running'" type="button" class="kt-v2-b disabled:opacity-50" :class="[BUTTON, 'border-coral/45 text-coral-shadow dark:text-coral-light']" :disabled="job.cancelling" data-test="job-stop" @click="stop(job)">
          <span class="i-carbon-stop-filled-alt shrink-0" /><span class="truncate">{{ t(job.cancelling ? "touch.jobs.stopping" : "touch.jobs.stop") }}</span>
        </button>
      </div>
    </footer>
  </TouchPage>
</template>

<script setup>
import { computed } from "vue"

import { MediaImage } from "@/features/markdown/media/MediaPreview.js"
import GivenFile from "@/features/chat/message/given/GivenFile.vue"
import WaitingLine from "@/features/chat/tools/WaitingLine.vue"
import { placeInChat, useWholeCall } from "@/features/chat/tools/useWholeCall"
import { useWhole } from "@/features/chat/whole/useWhole"
import WholeButton from "@/features/chat/whole/WholeButton.vue"
import { builtinToolBody } from "@/features/chat/tools/bodies/builtinToolBodies"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { fileScope } from "@/features/session/model/canvas/conversationFiles"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useStopJob } from "@/features/session/model/status/useStopJob"
import SubagentSide from "@/features/session/side/SubagentSide.vue"
import { durationLabel, findJob, jobText } from "@/features/session/touch/work/jobs"
import TouchPage from "@/features/phone/TouchPage.vue"
import { toolRenderers } from "@/ext/kinds/chat/renderers"
import { inConversation, safeMediaParts } from "@/features/markdown/media/mediaRefs"
import { useI18n } from "@/platform/i18n/i18n"
import { elapsedLabel } from "@/platform/time/elapsedLabel"

/** One job (`payload.id`): what it was given and its output, or the sub-agent's own conversation; stop it, or see it in its chat. */
const props = defineProps({ payload: { type: Object, required: true } })
defineEmits(["back"])

const HEAD = "pb-1.5 text-[13px] font-semibold text-warm-600 dark:text-warm-400"
const TEXT = "font-mono text-[13px] leading-5 whitespace-pre-wrap break-words text-warm-800 dark:text-warm-100"
const BUTTON = "flex-1 min-w-0 h-12 px-3 rounded-xl border flex items-center justify-center gap-2 text-[15px] font-medium active:bg-warm-200/60 dark:active:bg-warm-800"

const ctx = useSessionV2()
const chat = ctx.chat
const { t } = useI18n()
const { error, stop, ownerOf } = useStopJob(ctx)

const job = computed(() => findJob(chat, props.payload.id))
const whole = useWholeCall(
  () => job.value?.part || {},
  () => placeInChat(chat, job.value ? ownerOf(job.value) : ""),
)
const openWindow = useWhole()
// The page is as long as what it shows: only what it does not have is cut.
const isCut = computed(() => whole.lacks.value || output.value.includes("[output truncated: "))
const who = computed(() => (job.value ? creatureNameFor(ownerOf(job.value), chat._rootSourceName) : ""))
const title = computed(() => (job.value ? (job.value.sub ? t("touch.jobs.subagent", { name: job.value.name }) : job.value.name) : t("touch.session.jobs")))
const sub = computed(() => {
  if (!job.value) return ""
  const { state, startedAt, duration, waitingFor } = job.value
  // `_jobTick` is the chat store's 1 s clock while jobs run.
  const time = state === "running" ? (void chat._jobTick, elapsedLabel(startedAt)) : durationLabel(duration)
  return [who.value, waitingFor ? "" : t(state === "running" ? "touch.session.busy" : `touch.jobs.${state}`), time].filter(Boolean).join(" · ")
})
const body = computed(() => toolRenderers.get(job.value.part.name) || builtinToolBody(job.value.part))
const media = computed(() => safeMediaParts(job.value.part.resultParts, (url) => inConversation(url, fileScope(ctx, who.value))))
const output = computed(() => {
  const { result, resultParts } = job.value.part || {}
  const texts = (resultParts || []).filter((part) => part?.type === "text").map((part) => part.text)
  return texts.length ? texts.join("\n") : String(result || "").trimEnd()
})

function toChat() {
  chat.openTab(ownerOf(job.value))
  ctx.setTab("chat")
}
</script>
