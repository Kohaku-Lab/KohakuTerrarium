<template>
  <span v-if="call.prompt_tokens" data-testid="subagent-usage">{{ said({ in: call.prompt_tokens, cached: call.cached_tokens, out: call.completion_tokens }) }}</span>
</template>

<script setup>
import { useTokenWords } from "@/platform/cost/tokenWords"

/** The tokens a sub-agent has used so far. */
defineProps({ call: { type: Object, required: true } })

const said = useTokenWords()
</script>
