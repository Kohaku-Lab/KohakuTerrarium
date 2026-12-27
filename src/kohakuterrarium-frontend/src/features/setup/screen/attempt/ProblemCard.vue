<template>
  <section class="kt-v2-b rounded-xl border p-4 flex flex-col gap-3" :class="problem.step ? 'kt-v2-card' : 'border-coral/40 bg-coral/5'" :role="problem.step ? 'status' : 'alert'" data-control="setup.problem" :data-test="`setup-problem-${problem.id}`">
    <div>
      <h3 class="m-0 kt-text-body font-semibold text-warm-800 dark:text-warm-100 break-words">{{ problem.title.text }}</h3>
      <p class="m-0 mt-1 kt-text-caption leading-5 text-warm-600 dark:text-warm-300 break-words">{{ problem.cause.text }}</p>
      <p v-if="problem.said" class="m-0 mt-1 kt-text-caption leading-5 text-warm-500 [overflow-wrap:anywhere] select-text" data-test="setup-problem-said">{{ problem.said.text }}</p>
    </div>
    <details v-if="problem.detail" class="kt-text-caption text-warm-500">
      <summary class="min-h-8 flex items-center gap-1 cursor-pointer">{{ t("setup.details") }}<span class="i-carbon-chevron-down" aria-hidden="true" /></summary>
      <pre class="m-0 mt-1 font-mono kt-text-code leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">{{ problem.detail }}</pre>
    </details>
    <div v-if="open" class="flex flex-col gap-2" data-test="setup-problem-open">
      <PickList v-if="rows" :rows="rows" @pick="answer" />
      <AddressForm v-else-if="open.id === 'edit_address'" :apis="apis" :start="request" @send="answer" />
      <ValueForm v-else-if="FORMS[open.id]" :key="open.id" :kind="FORMS[open.id]" @send="answer" />
      <p v-else class="m-0 kt-text-caption leading-5 text-warm-600 dark:text-warm-300 break-words select-text">{{ open.text }}</p>
    </div>
    <div class="flex flex-wrap gap-2">
      <button v-for="(action, i) in problem.actions" :key="action.id" type="button" :class="i || form ? SECONDARY : PRIMARY" :data-test="`setup-act-${action.id}`" @click="act(action)">{{ action.label }}</button>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import { PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import AddressForm from "@/features/setup/screen/sources/AddressForm.vue"
import PickList from "@/features/setup/screen/PickList.vue"
import ValueForm from "@/features/setup/screen/ValueForm.vue"
import { openExternal } from "@/platform/links/openLinks"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What went wrong, why, and the ways out; a `step` only says what comes next. A way that needs an answer opens it
 * here; `act` then carries the action's id, the answer and the fields of the next
 * request that the action sets. `request` is the one that failed, `apis` the kinds of API an address can have.
 */
const props = defineProps({
  problem: { type: Object, required: true },
  request: { type: Object, default: null },
  apis: { type: Object, default: null },
})
const emit = defineEmits(["act", "copy"])

const FORMS = { edit_key: "key", edit_address: "address", choose_model: "model" }

const { t } = useI18n()
const open = ref(null)
// Whether a form with a button of its own is open.
const form = computed(() => Boolean(open.value && !rows.value && FORMS[open.value.id]))
const rows = computed(() => [open.value?.models, open.value?.providers].find((one) => one?.length))

const answer = (value) => emit("act", open.value.id, value, open.value.set)

function act(action) {
  if (action.url) return openExternal(action.url)
  if (action.command) {
    emit("copy", action.command)
    open.value = { id: action.id, text: action.command }
    return
  }
  if (FORMS[action.id] || action.providers || action.text) {
    open.value = open.value?.id === action.id ? null : action
    return
  }
  emit("act", action.id, "", action.set)
}
</script>
