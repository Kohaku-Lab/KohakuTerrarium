<template>
  <NewSessionSheet v-if="isCompact" :mode="mode" :initial-config="initialConfig" :initial-pwd="initialPwd" @close="$emit('close')" @started="$emit('started', $event)" />
  <NewSessionDialog v-else :mode="mode" :silent="silent" :initial-config="initialConfig" :initial-pwd="initialPwd" @close="$emit('close')" @started="$emit('started', $event)" />
</template>

<script setup>
import NewSessionDialog from "@/components/shell/newSession/NewSessionDialog.vue"
import NewSessionSheet from "@/components/shell/newSession/touch/NewSessionSheet.vue"
import { useDensity } from "@/composables/useDensity"

/** Starts a session: a sheet that begins with the message on a phone, the full dialog elsewhere. A phone always opens the chat, also when `silent`. */
defineProps({
  mode: { type: String, default: "creature" },
  silent: { type: Boolean, default: false },
  initialConfig: { type: String, default: "" },
  initialPwd: { type: String, default: "" },
})
defineEmits(["close", "started"])

const { isCompact } = useDensity()
</script>
