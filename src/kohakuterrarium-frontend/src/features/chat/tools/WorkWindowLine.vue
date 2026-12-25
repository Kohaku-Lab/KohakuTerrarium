<template>
  <div class="flex items-center gap-2 min-w-0 kt-text-caption text-warm-500" data-testid="work-window">
    <span class="i-carbon-application shrink-0" />
    <span class="truncate min-w-0" :title="title">{{ t("chat.call.worksIn", { name: title }) }}</span>
    <span v-if="users" class="shrink-0 px-1.5 rounded bg-amber/15 text-amber-shadow dark:text-amber-light" data-testid="work-window-yours">{{ t("chat.call.yourWindow") }}</span>
    <span class="flex-1" />
    <span v-if="failed" class="shrink-0 max-w-[50%] truncate text-coral" role="alert" :title="failed">{{ failed }}</span>
    <button v-if="job && terrariumAPI.stopCreatureTask" type="button" class="kt-tap-around shrink-0 px-2 rounded bg-coral/10 text-coral-shadow dark:text-coral-light hover:bg-coral/20 disabled:opacity-50" :class="isCompact ? 'h-7 px-3' : 'h-6 [@media(pointer:coarse)]:h-7 [@media(pointer:coarse)]:px-3'" :disabled="job.cancelling" :title="t('chat.call.stopHolder', { name: job.name })" data-testid="work-window-stop" @click.stop="stop">{{ t("chat.call.stopIt") }}</button>
  </div>
</template>

<script setup>
import { computed, inject, ref } from "vue"

import { useChatStore } from "@/features/chat/store/chat"
import { terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The window of the user's desktop a creature works in, with a button that stops the call `jobId`. */
const props = defineProps({
  title: { type: String, default: "" },
  users: { type: Boolean, default: false },
  jobId: { type: String, default: "" },
})

const chat = inject("chatStore", null) || useChatStore()
const { t } = useI18n()
const { isCompact } = useDensity()
const failed = ref("")
const job = computed(() => chat.runningJobs?.[props.jobId])

async function stop() {
  failed.value = ""
  try {
    await chat.stopTask(props.jobId)
  } catch (error) {
    failed.value = apiErrorDetail(error)
  }
}
</script>
