<template>
  <form class="flex flex-col gap-2" @submit.prevent="submit">
    <label>
      <span v-if="label" :class="LABEL">{{ label }}</span>
      <SecretInput ref="input" v-model="text" :class="[INPUT, error ? 'border-coral!' : '']" :aria-invalid="!!error" :data-test="testId" @update:model-value="error = ''" />
    </label>
    <p v-if="error" :class="ERROR" role="alert" :data-test="`${testId}-error`">{{ error }}</p>
    <p v-if="hint" :class="HINT">{{ hint }}</p>
    <CommandLine v-if="command" :command="command" :own-home="ownHome" />
    <div class="flex items-center justify-end gap-2 pt-1">
      <slot name="actions" />
      <button type="submit" :class="PRIMARY" :disabled="busy || !text.trim()" :data-test="`${testId}-submit`"><span v-if="busy" class="i-carbon-circle-dash animate-spin" />{{ action }}</button>
    </div>
  </form>
</template>

<script setup>
import { onMounted, ref } from "vue"

import SecretInput from "@/design/settings/SecretInput.vue"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import { ERROR, HINT, INPUT, LABEL, PRIMARY } from "@/features/accounts/hosts/fields/styles"

/** One secret that is tested before it is kept. `test` gets it and returns what is wrong, or nothing. `command` shows the secret where the server runs. */
const props = defineProps({
  label: { type: String, default: "" },
  hint: { type: String, default: "" },
  command: { type: String, default: "" },
  ownHome: { type: Boolean, default: false },
  action: { type: String, required: true },
  test: { type: Function, required: true },
  testId: { type: String, default: "token-field" },
})

const input = ref(null)
const text = ref("")
const error = ref("")
const busy = ref(false)

onMounted(() => input.value?.focus())

async function submit() {
  const token = text.value.trim()
  if (busy.value || !token) return
  busy.value = true
  try {
    error.value = (await props.test(token)) || ""
  } finally {
    busy.value = false
  }
  if (error.value) input.value?.focus()
}
</script>
