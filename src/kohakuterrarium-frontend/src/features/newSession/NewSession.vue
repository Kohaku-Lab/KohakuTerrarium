<template>
  <NewSessionSheet v-if="isCompact" :mode="mode" :initial-config="initialConfig" :initial-pwd="initialPwd" :initial-node="initialNode" :given="given" :begin="begin" @close="$emit('close')" @started="$emit('started', $event)" />
  <NewSessionDialog v-else :mode="mode" :silent="silent" :initial-config="initialConfig" :initial-pwd="initialPwd" :initial-node="initialNode" :begin="begin" @close="$emit('close')" @started="onStarted" />
</template>

<script setup>
import { NewSessionDialog } from "@/features/newSession/lazyDialog"
import { NewSessionSheet } from "@/features/newSession/lazySheets"
import { leaveFirstMessage } from "@/state/newSession/firstMessage"
import { useDensity } from "@/platform/device/useDensity"

/** Starts a session: a sheet that begins with the message on a phone, the full dialog elsewhere. A phone always opens the chat, also when `silent`. */
const props = defineProps({
  mode: { type: String, default: "creature" },
  silent: { type: Boolean, default: false },
  initialConfig: { type: String, default: "" },
  initialPwd: { type: String, default: "" },
  initialNode: { type: String, default: "_host" },
  /** `{text, attachments}` that its first message begins with. */
  given: { type: Object, default: null },
  /** `{practice, message, waits, waiting}` for the first one: the folder is asked, with the practice folder as a choice; `waiting` shows the package `waits` that is on its way. */
  begin: { type: Object, default: null },
})
const emit = defineEmits(["close", "started"])

function onStarted(session) {
  if (props.given) leaveFirstMessage(session.id, { ...props.given, send: false })
  emit("started", session)
}

const { isCompact } = useDensity()
</script>
