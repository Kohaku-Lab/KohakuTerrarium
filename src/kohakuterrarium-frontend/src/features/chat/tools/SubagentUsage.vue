<template>
  <span v-if="call.prompt_tokens" data-testid="subagent-usage">
    {{ t("common.in") }}: {{ call.prompt_tokens.toLocaleString() }}
    <span v-if="call.cached_tokens > 0" class="text-aquamarine-shadow dark:text-aquamarine-light" :title="t('chat.cachedInputTokens')">(cache {{ call.cached_tokens.toLocaleString() }})</span>
    {{ t("common.out") }}: {{ (call.completion_tokens || 0).toLocaleString() }}
  </span>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** The tokens a sub-agent has used so far, in the words of the chat's own usage line. */
defineProps({ call: { type: Object, required: true } })

const { t } = useI18n()
</script>
