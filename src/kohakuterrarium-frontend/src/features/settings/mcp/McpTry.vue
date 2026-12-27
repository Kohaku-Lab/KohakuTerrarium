<template>
  <div class="kt-text-caption" role="status" data-test="mcp-try-result">
    <span v-if="result.busy" class="text-warm-500">{{ t(program ? "settings.mcp.starting" : "settings.mcp.connecting") }}</span>
    <details v-else-if="result.ok" class="text-warm-600 dark:text-warm-300">
      <summary class="cursor-pointer">
        <span class="i-carbon-checkmark-filled mr-1 align-middle text-iolite" />
        {{ result.elapsed_ms == null ? t("settings.mcp.connected", { n: result.tool_count }) : t("settings.mcp.testOk", { tools: result.tool_count, ms: result.elapsed_ms }) }}
      </summary>
      <div class="mt-1 font-mono [overflow-wrap:anywhere]">{{ (result.tools || []).join(", ") }}</div>
    </details>
    <template v-else>
      <span class="text-coral">
        <span class="i-carbon-warning-alt-filled mr-1 align-middle" />
        {{ refused ? t("settings.mcp.testFailed") : result.error || t("settings.mcp.testFailed") }}
      </span>
      <p v-if="refused" class="m-0 mt-1 break-words whitespace-pre-line text-warm-600 dark:text-warm-300" data-test="mcp-refused">{{ refused }}</p>
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { saidOfService } from "@/features/chat/message/refused/refusedTool.js"
import { useI18n } from "@/platform/i18n/i18n"

/** How the test of an MCP server goes or went; ``program`` for one that KT starts. */
const props = defineProps({
  result: { type: Object, required: true },
  program: { type: Boolean, default: false },
  /** Whether what it says to do, in Settings, is about this server. */
  help: { type: Boolean, default: true },
})
const { t } = useI18n()

const refused = computed(() => (props.result.ok ? "" : saidOfService(t, props.result.error, { help: props.help })))
</script>
