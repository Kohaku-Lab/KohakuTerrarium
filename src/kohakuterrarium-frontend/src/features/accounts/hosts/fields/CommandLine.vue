<template>
  <div v-bind="$attrs" class="kt-v2-edge kt-v2-panel rounded-lg border flex items-center gap-1 pl-3 pr-1">
    <code class="flex-1 min-w-0 py-2 font-mono kt-text-code leading-5 text-warm-700 dark:text-warm-200 break-words select-all" data-test="command"
      ><template v-for="(word, at) in line.split(' ')" :key="at"
        >{{ at ? " " : "" }}<span class="inline-block max-w-full align-top [overflow-wrap:anywhere]">{{ word }}</span></template
      ></code
    >
    <button type="button" class="w-11 h-11 sm:w-9 sm:h-9 shrink-0 flex items-center justify-center rounded-md border-none bg-transparent text-warm-500 hover:text-iolite dark:hover:text-iolite-light" :title="t(copied ? 'hosts.copied' : 'hosts.copy')" :aria-label="t(copied ? 'hosts.copied' : 'hosts.copy')" data-test="command-copy" @click="copy(line)"><span :class="copied ? 'i-carbon-checkmark text-aquamarine' : 'i-carbon-copy'" class="kt-text-emphasis" /></button>
  </div>
  <p v-if="ownHome" :class="HINT" data-test="command-home">{{ t("hosts.ownHome") }}</p>
</template>

<script setup>
import { computed } from "vue"

import { HINT } from "@/features/accounts/hosts/fields/styles"
import { useCopy } from "@/platform/clipboard/useCopy"
import { useI18n } from "@/platform/i18n/i18n"

defineOptions({ inheritAttrs: false })

/** A command to run elsewhere, with a button that copies it; only a word longer than the line breaks. */
const props = defineProps({
  command: { type: String, required: true },
  /** Whether that server keeps its files in another folder than the usual one. */
  ownHome: { type: Boolean, default: false },
})

const { t } = useI18n()
// The folder itself is not told: the reader may have no login.
const line = computed(() => (props.ownHome ? `${props.command} --home-dir FOLDER` : props.command))
const { copied, copy } = useCopy()
</script>
