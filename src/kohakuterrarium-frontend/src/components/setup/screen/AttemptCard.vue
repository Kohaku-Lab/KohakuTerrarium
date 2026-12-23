<template>
  <div class="flex flex-col gap-4" data-test="setup-attempt" aria-live="polite">
    <ul v-if="state.checks.length || state.notices.length" class="kt-v2-card m-0 p-4 list-none flex flex-col gap-2 text-sm text-warm-700 dark:text-warm-200">
      <li v-for="row in state.checks" :key="row.id" class="flex items-start gap-2.5" :data-test="`setup-check-${row.id}`">
        <span :class="row.done ? 'i-carbon-checkmark-filled text-sage' : state.running ? 'i-carbon-circle-dash animate-spin text-iolite' : 'i-carbon-subtract text-warm-400'" class="mt-0.5 shrink-0" aria-hidden="true" /><span class="min-w-0 break-words">{{ row.text }}</span>
      </li>
      <li v-for="(line, i) in state.notices" :key="`n${i}`" class="text-[13px] leading-5 text-warm-500" data-test="setup-notice">{{ line }}</li>
    </ul>
    <p v-else-if="state.running && !state.signIn" class="m-0 flex items-center gap-2 text-sm text-warm-500"><span class="i-carbon-circle-dash animate-spin" />{{ t("common.loading") }}</p>

    <section v-if="state.signIn" class="kt-v2-card p-4 flex flex-col gap-3" data-test="setup-sign-in">
      <template v-if="state.signIn.code">
        <p :class="HINT">{{ t("setup.signIn.code") }}</p>
        <div class="flex items-center gap-2">
          <output class="flex-1 min-w-0 font-mono text-2xl tracking-widest select-all text-warm-800 dark:text-warm-100" data-test="setup-sign-in-code">{{ state.signIn.code }}</output>
          <button type="button" :class="SECONDARY" data-test="setup-copy-code" @click="copy(state.signIn.code)">{{ t(copied === state.signIn.code ? "setup.copied" : "setup.copy") }}</button>
        </div>
      </template>
      <p v-else :class="HINT">{{ t("setup.signIn.browser") }}</p>
      <div class="flex flex-wrap gap-2">
        <button type="button" :class="PRIMARY" data-test="setup-open-page" @click="openExternal(state.signIn.url)"><span class="i-carbon-launch" />{{ t("setup.signIn.open") }}</button>
        <button type="button" :class="SECONDARY" data-test="setup-copy-page" @click="copy(state.signIn.url)">{{ t(copied === state.signIn.url ? "setup.copied" : "setup.signIn.copy") }}</button>
      </div>
      <p v-if="copied === MANUAL" class="m-0 text-[13px] leading-5 text-warm-500 break-all select-all">{{ state.signIn.url }}</p>
      <ValueForm v-if="state.signIn.paste" kind="code" @send="$emit('code', $event)" />
      <button v-else-if="!state.signIn.code" type="button" :class="LINK" class="self-start text-left !whitespace-normal" data-test="setup-by-code" @click="$emit('by-code')">{{ t("setup.signIn.byCode") }}</button>
    </section>

    <section v-if="state.models" class="flex flex-col gap-2" data-test="setup-models">
      <h3 class="m-0 text-sm font-medium text-warm-800 dark:text-warm-100">{{ state.models.title.text }}</h3>
      <PickList :rows="state.models.models" @pick="$emit('act', 'choose_model', $event)" />
    </section>

    <ProblemCard v-if="state.problem" :problem="state.problem" :address="request?.base_url || ''" @act="(id, value) => $emit('act', id, value)" @copy="copy" />
    <p v-if="state.error" :class="ERROR" role="alert" data-test="setup-error">{{ state.error }}</p>

    <button type="button" :class="LINK" class="self-start" data-test="setup-cancel" @click="$emit('cancel')">{{ t(state.running ? "common.cancel" : "common.back") }}</button>
  </div>
</template>

<script setup>
import { ref } from "vue"

import { ERROR, HINT, LINK, PRIMARY, SECONDARY } from "@/components/hosts/fields/styles"
import PickList from "@/components/setup/screen/PickList.vue"
import ProblemCard from "@/components/setup/screen/ProblemCard.vue"
import ValueForm from "@/components/setup/screen/ValueForm.vue"
import { copyText } from "@/public/chat/clipboard"
import { openExternal } from "@/utils/externalLinks"
import { useI18n } from "@/utils/i18n"

/**
 * One attempt as it runs: what is done, the sign-in it waits for, a choice of
 * models, or what went wrong. `act` carries an action of a problem and its answer.
 */
defineProps({
  state: { type: Object, required: true },
  request: { type: Object, default: null },
})
defineEmits(["act", "code", "by-code", "cancel"])

const MANUAL = Symbol("manual")
const { t } = useI18n()
const copied = ref("")

async function copy(text) {
  try {
    await copyText(text)
    copied.value = text
  } catch {
    // Without a clipboard the text is shown to select by hand.
    copied.value = MANUAL
  }
}
</script>
