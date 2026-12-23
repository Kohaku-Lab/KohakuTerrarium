<template>
  <form v-if="!number" class="flex flex-col gap-2" data-test="page-code-form" @submit.prevent="send">
    <p :class="HINT">{{ t("hosts.page.where") }}</p>
    <label>
      <span :class="LABEL">{{ t("hosts.page.label") }}</span>
      <input ref="input" v-model="text" type="text" autocomplete="off" autocapitalize="characters" spellcheck="false" :class="[INPUT, 'font-mono uppercase tracking-widest', error ? 'border-coral!' : '']" :aria-invalid="!!error" data-test="page-code" @input="error = ''" />
    </label>
    <p v-if="error" :class="ERROR" role="alert" data-test="page-code-error">{{ error }}</p>
    <div class="flex justify-end pt-1">
      <button type="submit" :class="PRIMARY" :disabled="busy || !text.trim()" data-test="page-code-submit"><span v-if="busy" class="i-carbon-circle-dash animate-spin" />{{ t("hosts.add.next") }}</button>
    </div>
    <p :class="HINT">{{ t("hosts.page.otherWays") }}</p>
  </form>
  <div v-else class="flex flex-col gap-3" aria-live="polite" data-test="page-code-waits">
    <p :class="HINT">{{ t("hosts.page.compare") }}</p>
    <p class="m-0 text-center font-mono text-4xl tracking-[0.3em] pl-[0.3em] py-2 text-warm-800 dark:text-warm-100" data-test="page-number">{{ number }}</p>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue"

import { ERROR, HINT, INPUT, LABEL, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import { bringCode, waitForAnswer } from "@/platform/hosts/pairPage"
import { useI18n } from "@/platform/i18n/i18n"

/** Asks for the code that the server at `url` shows, then waits until this page is allowed there. A `code` that is already known is brought at once. */
const SETTLE_MS = 4000

const props = defineProps({
  url: { type: String, required: true },
  code: { type: String, default: "" },
})
const emit = defineEmits(["allowed"])

const { t } = useI18n()
const input = ref(null)
const text = ref(props.code)
const error = ref("")
const busy = ref(false)
const number = ref("")
let left = false

onMounted(() => (props.code ? send() : input.value?.focus()))
onBeforeUnmount(() => (left = true))

async function send() {
  const code = text.value.trim()
  if (busy.value || !code) return
  busy.value = true
  error.value = ""
  try {
    const started = await bringCode(props.url, code)
    if (!started) return (error.value = t("hosts.page.wrong"))
    number.value = started.number
    const answer = await waitForAnswer(props.url, started.ticket, () => left)
    if (!answer) return
    if (answer.state === "allowed" && answer.key) {
      emit("allowed", answer.key)
      // Whoever holds this field takes it away once the key works.
      await new Promise((done) => setTimeout(done, SETTLE_MS))
      if (left) return
    }
    text.value = number.value = ""
    error.value = t(answer.state === "refused" ? "hosts.page.refused" : "hosts.page.over")
  } catch {
    error.value = t("hosts.problem.unreachable")
  } finally {
    busy.value = false
  }
}
</script>
