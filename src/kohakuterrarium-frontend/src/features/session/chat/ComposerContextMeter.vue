<template>
  <button v-if="row && row.maxContext" type="button" class="kt-v2-ctx group h-7 px-1.5 rounded-md kt-text-caption font-mono" :title="title" :aria-label="title" data-test="v2-composer-context" @click="session.openWidget('usage')">
    <span class="flex items-center justify-center gap-1.5" :class="TONE[row.tone]" data-test="context-tone">
      <svg viewBox="0 0 16 16" class="w-3.5 h-3.5 -rotate-90 shrink-0" aria-hidden="true">
        <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-opacity="0.2" stroke-width="2.5" />
        <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" :stroke-dasharray="`${(row.pct / 100) * CIRC} ${CIRC}`" />
      </svg>
      <span v-if="row.lastPrompt" class="kt-v2-ctx__figures">{{ formatTokens(row.lastPrompt) }}/{{ formatTokens(row.limit) }}</span>
    </span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { formatTokens } from "@/features/session/model/settings/settingsModel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useContextFill } from "@/features/session/model/status/useUsage"
import { useV2T } from "@/features/session/model/v2Strings"

/**
 * How full the open conversation is, of what it is kept to or its model holds, as a ring and
 * figures once something was sent; it turns amber, then coral, as it nears compaction. Opens the
 * Usage widget.
 */
const CIRC = 2 * Math.PI * 6
// On the content: buttons inside the composer take over its text colour.
const TONE = {
  ok: "text-warm-500 group-hover:text-warm-600 dark:group-hover:text-warm-200",
  warn: "text-amber",
  bad: "text-coral",
}

const props = defineProps({ tabKey: { type: String, default: null } })
const t = useV2T()
const session = useSessionV2()
const { activeContext: row } = useContextFill(session, () => props.tabKey)

const title = computed(() => {
  const r = row.value
  if (!r) return ""
  const base = t("composer.context", { used: r.lastPrompt.toLocaleString(), max: r.limit.toLocaleString(), pct: r.pct })
  if (r.limit < r.maxContext) return `${base} · ${t("status.contextKept", { limit: formatTokens(r.limit), max: formatTokens(r.maxContext) })}`
  return r.compactPct ? `${base} · ${t("composer.contextCompact", { pct: r.compactPct })}` : base
})
</script>

<style scoped>
.kt-v2-ctx:hover {
  background: color-mix(in srgb, currentColor 10%, transparent);
}
@container (max-width: 30rem) {
  .kt-v2-ctx__figures {
    display: none;
  }
}
/* Beside an open side there is room for the model only; the dock shows the fill too. */
@container (max-width: 18rem) {
  .kt-v2-ctx {
    display: none;
  }
}
</style>
