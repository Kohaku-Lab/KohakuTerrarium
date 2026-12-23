<template>
  <form class="flex flex-col gap-2" @submit.prevent="send">
    <label :class="LABEL" class="!mb-0" :for="id">{{ t(`setup.value.${kind}`) }}</label>
    <div class="flex gap-2 max-sm:flex-col">
      <input :id="id" ref="field" v-model="value" :type="kind === 'key' ? 'password' : 'text'" :class="INPUT" class="flex-1" autocomplete="off" autocapitalize="off" spellcheck="false" :placeholder="PLACEHOLDERS[kind]" :data-test="`setup-value-${kind}`" />
      <button type="submit" :class="PRIMARY" :disabled="!value.trim()" data-test="setup-value-send">{{ t("setup.value.send") }}</button>
    </div>
    <p v-if="kind !== 'model'" :class="HINT">{{ t(`setup.value.${kind}Hint`) }}</p>
  </form>
</template>

<script setup>
import { onMounted, ref, useId } from "vue"

import { HINT, INPUT, LABEL, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import { useI18n } from "@/platform/i18n/i18n"

/** One typed answer: a `key`, an `address`, a `model` or a sign-in `code`. */
const props = defineProps({
  kind: { type: String, required: true },
  start: { type: String, default: "" },
})
const emit = defineEmits(["send"])

const PLACEHOLDERS = { key: "sk-…", address: "http://127.0.0.1:11434/v1" }

const { t } = useI18n()
const id = useId()
const field = ref(null)
const value = ref(props.start)

function send() {
  if (value.value.trim()) emit("send", value.value.trim())
}
onMounted(() => field.value?.focus())
</script>
