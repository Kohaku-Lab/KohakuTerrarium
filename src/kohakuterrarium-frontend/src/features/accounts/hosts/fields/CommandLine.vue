<template>
  <div class="kt-v2-edge kt-v2-panel rounded-lg border flex items-center gap-1 pl-3 pr-1">
    <code class="flex-1 min-w-0 py-2 font-mono kt-text-code leading-5 text-warm-700 dark:text-warm-200 break-words select-all" data-test="command">{{ command }}</code>
    <button type="button" class="w-11 h-11 sm:w-9 sm:h-9 shrink-0 flex items-center justify-center rounded-md border-none bg-transparent text-warm-500 hover:text-iolite dark:hover:text-iolite-light" :title="t(copied ? 'hosts.copied' : 'hosts.copy')" :aria-label="t(copied ? 'hosts.copied' : 'hosts.copy')" data-test="command-copy" @click="copy(command)"><span :class="copied ? 'i-carbon-checkmark text-aquamarine' : 'i-carbon-copy'" class="kt-text-emphasis" /></button>
  </div>
</template>

<script setup>
import { useCopy } from "@/platform/clipboard/useCopy"
import { useI18n } from "@/platform/i18n/i18n"

/** A command to run elsewhere, with a button that copies it. */
defineProps({ command: { type: String, required: true } })

const { t } = useI18n()
const { copied, copy } = useCopy()
</script>
