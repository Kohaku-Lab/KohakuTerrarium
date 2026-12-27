<template>
  <div class="flex flex-col gap-2" data-test="history-quote">
    <div v-if="loading" class="kt-text-caption text-warm-500">{{ t("sessions.loading") }}</div>
    <div v-else-if="error" class="kt-text-caption text-coral" role="alert">{{ error }}</div>
    <div v-else-if="!exchanges.length" class="kt-text-caption text-warm-500">{{ t("lab.history.noExchanges") }}</div>
    <div v-for="e in error ? [] : exchanges" :key="e.turn" class="flex flex-col gap-1" :data-test="`history-exchange-${e.turn}`">
      <div class="flex items-start gap-2">
        <span class="shrink-0 w-14 pt-0.5 kt-text-micro font-mono text-warm-400">{{ t("lab.history.turnN", { n: e.turn }) }}</span>
        <blockquote class="min-w-0 flex-1 m-0 pl-2 border-0 border-l-2 border-solid border-iolite/60 kt-text-body text-warm-800 dark:text-warm-100 whitespace-pre-wrap break-words line-clamp-3" :class="e.by === undefined ? '' : '!border-warm-300 dark:!border-warm-600'">
          <span v-if="e.by" class="kt-text-caption text-warm-500" data-test="history-said-by">{{ e.by }}: </span>{{ e.user }}
        </blockquote>
      </div>
      <div class="flex items-start gap-2">
        <span class="shrink-0 w-14" />
        <p class="min-w-0 flex-1 m-0 pl-2 border-0 border-l-2 border-solid border-warm-300 dark:border-warm-600 kt-text-caption whitespace-pre-wrap break-words line-clamp-4" :class="e.reply ? 'text-warm-600 dark:text-warm-300' : 'italic text-warm-400'">{{ plainText(e.reply) || t("lab.history.noReply") }}</p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import { sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { plainText } from "@/state/message/plainText"

/**
 * The last few prompts and replies of a saved session, quoted — what the
 * session was doing when it was last used. Loads when shown, unless they are
 * `given`, as null until they are there.
 */
const props = defineProps({
  sessionKey: { type: String, required: true },
  limit: { type: Number, default: 3 },
  reloadKey: { type: [String, Number], default: "" },
  given: { type: [Array, null], default: undefined },
})

const { t } = useI18n()
const read = ref([])
const exchanges = computed(() => props.given ?? read.value)
const reads = ref(false)
const loading = computed(() => reads.value || props.given === null)
const error = ref("")
let request = 0

async function load() {
  if (props.given !== undefined) return
  const mine = ++request
  reads.value = true
  error.value = ""
  try {
    const data = await sessionAPI.getExchanges(props.sessionKey, props.limit)
    if (mine === request) read.value = data?.exchanges || []
  } catch (err) {
    if (mine === request) error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    if (mine === request) reads.value = false
  }
}

watch(() => [props.sessionKey, props.reloadKey], load)
onMounted(load)
</script>
