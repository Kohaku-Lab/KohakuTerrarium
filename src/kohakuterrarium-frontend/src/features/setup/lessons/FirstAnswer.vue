<template><span hidden /></template>

<script setup>
import { computed, watch } from "vue"

import { follow, loadSetup } from "@/features/setup/state"
import { useChatStore } from "@/features/chat/store/chat"
import { setupAPI } from "@/features/setup/setupApi"

/** Watches the first session until it has answered, which ends the first run. */
const chat = useChatStore()

const says = (message) => message.role === "assistant" && (hasText(message.content) || (message.parts || []).some((part) => part.type === "text" && hasText(part.content)))
const hasText = (value) => typeof value === "string" && value.trim() !== ""
const answered = computed(() => !chat.anyProcessing && Object.values(chat.messagesByTab).some((rows) => rows.some(says)))

watch(
  answered,
  async (yes) => {
    if (!yes) return
    try {
      await setupAPI.answered()
    } catch {
      // Asked again when the session is opened the next time.
      return
    }
    follow(null)
    await loadSetup()
  },
  { immediate: true },
)
</script>
