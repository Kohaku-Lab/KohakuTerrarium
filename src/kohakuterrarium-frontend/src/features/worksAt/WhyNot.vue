<template>
  <span class="min-w-0 break-words" data-test="place-why-not"
    >{{ signsShown(sentence) }}<slot /><button v-if="raw" type="button" class="ml-1.5 p-0 bg-transparent border-none kt-text-caption text-warm-500 underline underline-offset-2 hover:text-warm-700 dark:hover:text-warm-300" :aria-expanded="open" data-test="place-raw" @click="open = !open">{{ t("worksAt.details") }}</button><code v-if="raw && open" class="block mt-1 font-mono kt-text-code whitespace-pre-wrap break-all text-warm-600 dark:text-warm-300">{{ signsShown(raw) }}</code></span
  >
</template>

<script setup>
import { computed, ref } from "vue"

import { signsShown } from "@/design/format/signs"
import { rawReason, reasonText } from "@/features/worksAt/reasons"
import { useI18n } from "@/platform/i18n/i18n"

/** Why a place does not answer in a plain sentence, and behind it what the program itself said. */
const props = defineProps({
  reason: { type: Object, default: null },
  label: { type: String, default: "" },
})
const { t } = useI18n()
const open = ref(false)
/** With the space that a sentence of most languages needs before the next one. */
const sentence = computed(() => reasonText(props.reason, t, props.label).replace(/[^。]$/, "$& "))
const raw = computed(() => rawReason(props.reason))
</script>
