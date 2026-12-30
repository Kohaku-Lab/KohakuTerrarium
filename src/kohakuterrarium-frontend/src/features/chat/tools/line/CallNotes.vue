<template>
  <WaitingLine v-if="running" :job-id="String(tc.jobId || tc.id || '')" class="px-3 pb-1.5" :class="tc.kind === 'subagent' ? 'bg-taaffeite/8 dark:bg-taaffeite/12' : 'bg-sapphire/8 dark:bg-sapphire/12'" />
  <p v-if="held" class="m-0 px-3 pb-1.5 kt-text-caption text-amber-shadow dark:text-amber-light bg-sapphire/8 dark:bg-sapphire/12" data-testid="tool-held">{{ held }}</p>
  <WorkWindowLine v-if="running && atWork" :title="atWork.title" :users="atWork.users" :job-id="String(tc.jobId || tc.id || '')" class="px-3 pb-1.5 bg-sapphire/8 dark:bg-sapphire/12" />
</template>

<script setup>
import { computed, inject } from "vue"

import { useChatStore } from "@/features/chat/store/chat"
import { worksAtScreen } from "@/features/chat/tools/screen/screenLink.js"
import WaitingLine from "@/features/chat/tools/WaitingLine.vue"
import WorkWindowLine from "@/features/chat/tools/WorkWindowLine.vue"

import { useCallState } from "./callState.js"

/** What stands under the line of a call: what it waits for, why its message is held, and the window of the user it works in. */
const props = defineProps({ tc: { type: Object, required: true } })

const chat = inject("chatStore", null) || useChatStore()
const { running, held } = useCallState(() => props.tc)

/** The window of the user's desktop this call works in, unless it waits for the user now. */
const atWork = computed(() => {
  const job = chat.runningJobs?.[props.tc.jobId || props.tc.id]
  if (!job || !worksAtScreen(props.tc)) return null
  return job.waitingFor?.id === "user" ? null : job.worksIn
})
</script>
