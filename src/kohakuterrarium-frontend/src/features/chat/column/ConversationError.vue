<template>
  <div v-if="conversation.error.value" class="flex items-center gap-2 kt-text-caption text-coral" role="alert">
    <span class="flex-1 min-w-0 line-clamp-3 [overflow-wrap:anywhere]">{{ conversation.error.value }}</span>
    <button type="button" class="i-carbon-close shrink-0 hover:text-coral-shadow" :title="t('common.close')" :aria-label="t('common.close')" @click="conversation.error.value = ''" />
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** What went wrong while reading a conversation (`useConversation`), until it is closed. */
defineProps({ conversation: { type: Object, required: true } })
const { t } = useI18n()
</script>
