<template>
  <div class="kt-v2-edge kt-v2-panel rounded-lg border flex items-center gap-1 pl-3 pr-1">
    <code class="flex-1 min-w-0 py-2 font-mono text-xs leading-5 text-warm-700 dark:text-warm-200 break-words select-all" data-test="command">{{ line }}</code>
    <button type="button" class="w-11 h-11 sm:w-9 sm:h-9 shrink-0 flex items-center justify-center rounded-md border-none bg-transparent text-warm-500 hover:text-iolite dark:hover:text-iolite-light" :title="t(copied ? 'hosts.copied' : 'hosts.copy')" :aria-label="t(copied ? 'hosts.copied' : 'hosts.copy')" data-test="command-copy" @click="copy"><span :class="copied ? 'i-carbon-checkmark text-aquamarine' : 'i-carbon-copy'" class="text-base" /></button>
  </div>
  <p v-if="ownHome" :class="HINT" data-test="command-home">{{ t("hosts.ownHome") }}</p>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from "vue"

import { HINT } from "@/features/accounts/hosts/fields/styles"
import { copyText } from "@/platform/clipboard/clipboard"
import { useI18n } from "@/platform/i18n/i18n"

/** A `kt` command to run on the computer of a server, with a button that copies it. */
const props = defineProps({
  command: { type: String, required: true },
  /** Whether that server keeps its files in another folder than the usual one. */
  ownHome: { type: Boolean, default: false },
})

const { t } = useI18n()
// The folder itself is not told: the reader may have no login.
const line = computed(() => (props.ownHome ? `${props.command} --home-dir FOLDER` : props.command))
const copied = ref(false)
let timer = 0

async function copy() {
  copied.value = await copyText(line.value).then(
    () => true,
    () => false,
  )
  clearTimeout(timer)
  timer = setTimeout(() => (copied.value = false), 2000)
}
onBeforeUnmount(() => clearTimeout(timer))
</script>
