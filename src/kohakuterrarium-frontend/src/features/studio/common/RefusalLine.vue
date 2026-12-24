<template>
  <div class="shrink-0 flex items-center gap-2 px-3 py-1.5 kt-text-caption border-b bg-amber/10 dark:bg-amber/15 border-amber/30 text-amber-shadow dark:text-amber" role="status" data-test="studio-refusal">
    <div class="i-carbon-warning-alt kt-text-body shrink-0" />
    <span class="min-w-0 [overflow-wrap:anywhere]">{{ text }}</span>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()

const props = defineProps({
  /** The error of the view change or save that was refused. */
  refusal: { type: Object, required: true },
  /** The view it was refused in. */
  mode: { type: String, default: "simple" },
  /** Whether it was a save, whatever the reason. */
  unsaved: Boolean,
})

const text = computed(() => {
  const { code, message, raw } = props.refusal
  if (code === "not_python") return t(raw?.part ? "studio.module.refused.body" : "studio.module.refused.source", raw)
  if (code === "roundtrip_failed") return t(props.mode === "raw" ? "studio.module.refused.toForm" : "studio.module.refused.toSource", { reason: message })
  const reason = message || t("studio.common.error")
  return props.unsaved || code === "write_failed" ? t("studio.frame.notSaved", { reason }) : reason
})
</script>
