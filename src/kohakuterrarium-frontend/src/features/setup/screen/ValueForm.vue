<template>
  <form class="flex flex-col gap-2" @submit.prevent="send">
    <label :class="LABEL" class="!mb-0" :for="id">{{ t(`setup.value.${kind}`) }}</label>
    <div class="flex gap-2 max-sm:flex-col">
      <SecretInput v-if="kind === 'key'" :id="id" ref="field" v-model="value" :class="INPUT" class="flex-1" placeholder="sk-…" data-control="setup.value:key" data-test="setup-value-key" />
      <input v-else :id="id" ref="field" v-model="value" type="text" :class="INPUT" class="flex-1" autocomplete="off" autocapitalize="off" spellcheck="false" :data-control="`setup.value:${kind}`" :data-test="`setup-value-${kind}`" />
      <button type="submit" :class="PRIMARY" :disabled="!value.trim()" data-control="setup.send" data-test="setup-value-send">{{ t("setup.value.send") }}</button>
    </div>
    <p v-if="HINTED.includes(kind)" :class="HINT">{{ t(`setup.value.${kind}Hint`) }}</p>
  </form>
</template>

<script setup>
import { onMounted, ref, useId } from "vue"

import SecretInput from "@/design/settings/SecretInput.vue"
import { HINT, INPUT, LABEL, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import { useI18n } from "@/platform/i18n/i18n"

/** One typed answer: a `key`, a `model`, a sign-in `code`, or the address at which it `returned`. */
defineProps({ kind: { type: String, required: true } })
const emit = defineEmits(["send"])

const HINTED = ["key", "code"]

const { t } = useI18n()
const id = useId()
const field = ref(null)
const value = ref("")

function send() {
  if (value.value.trim()) emit("send", value.value.trim())
}
onMounted(() => field.value?.focus())
</script>
