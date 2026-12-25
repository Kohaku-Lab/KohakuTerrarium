<template>
  <NewSessionSheet v-if="isCompact" :mode="mode" :initial-config="initialConfig" :initial-pwd="initialPwd" :initial-node="initialNode" @close="$emit('close')" @started="$emit('started', $event)" />
  <NewSessionDialog v-else :mode="mode" :silent="silent" :initial-config="initialConfig" :initial-pwd="initialPwd" :initial-node="initialNode" @close="$emit('close')" @started="$emit('started', $event)" />
</template>

<script setup>
import { NewSessionDialog } from "@/features/shell/newSession/lazyDialog"
import { NewSessionSheet } from "@/features/shell/newSession/lazySheets"
import { useDensity } from "@/platform/device/useDensity"

/** Starts a session: a sheet that begins with the message on a phone, the full dialog elsewhere. A phone always opens the chat, also when `silent`. */
defineProps({
  mode: { type: String, default: "creature" },
  silent: { type: Boolean, default: false },
  initialConfig: { type: String, default: "" },
  initialPwd: { type: String, default: "" },
  initialNode: { type: String, default: "_host" },
})
defineEmits(["close", "started"])

const { isCompact } = useDensity()
</script>
