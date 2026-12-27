<template>
  <div class="flex flex-col gap-4" data-test="setup-attempt" aria-live="polite">
    <ul v-if="state.checks.length || state.notices.length" class="kt-v2-card m-0 p-4 list-none flex flex-col gap-2 kt-text-body text-warm-700 dark:text-warm-200">
      <li v-for="row in state.checks" :key="row.id" class="flex items-start gap-2.5" :data-test="`setup-check-${row.id}`">
        <span :class="row.done ? 'i-carbon-checkmark-filled text-sage' : state.running ? 'i-carbon-circle-dash animate-spin text-iolite' : 'i-carbon-subtract text-warm-400'" class="mt-0.5 shrink-0" aria-hidden="true" /><span class="min-w-0 break-words">{{ row.text }}</span>
      </li>
      <li v-for="(line, i) in state.notices" :key="`n${i}`" class="kt-text-caption leading-5 text-warm-500" data-test="setup-notice">{{ line }}</li>
    </ul>
    <p v-else-if="state.running && !state.signIn" class="m-0 flex items-center gap-2 kt-text-body text-warm-500"><span class="i-carbon-circle-dash animate-spin" />{{ t("common.loading") }}</p>

    <SignInCard v-if="state.signIn" :sign-in="state.signIn" @code="$emit('code', $event)" @by-code="$emit('by-code')" />

    <section v-if="state.models" class="flex flex-col gap-2" data-control="setup.models" data-test="setup-models">
      <h3 class="m-0 kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ state.models.title.text }}</h3>
      <PickList :rows="state.models.models" @pick="$emit('act', 'choose_model', $event, state.models.set)" />
    </section>

    <ProblemCard v-if="state.problem" :problem="state.problem" :request="request" :apis="apis" @act="(...way) => $emit('act', ...way)" @copy="copy" />
    <p v-if="state.error" :class="ERROR" role="alert" data-test="setup-error">{{ state.error }}</p>

    <button v-if="closable || state.running" type="button" :class="LINK" class="self-start -ml-1" data-test="setup-cancel" @click="$emit('cancel')">{{ t(state.running ? "common.cancel" : "common.back") }}</button>
  </div>
</template>

<script setup>
import { ERROR, LINK } from "@/features/accounts/hosts/fields/styles"
import PickList from "@/features/setup/screen/PickList.vue"
import ProblemCard from "@/features/setup/screen/attempt/ProblemCard.vue"
import SignInCard from "@/features/setup/screen/SignInCard.vue"
import { useCopy } from "@/platform/clipboard/useCopy"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One attempt as it runs: what is done, the sign-in it waits for, a choice of
 * models, or what went wrong. `act` carries an action of a problem, its answer and what
 * it sets in the next request.
 */
defineProps({
  state: { type: Object, required: true },
  request: { type: Object, default: null },
  apis: { type: Object, default: null },
  // Whether the card has a Back once the attempt is over.
  closable: { type: Boolean, default: true },
})
defineEmits(["act", "code", "by-code", "cancel"])

const { t } = useI18n()
const { copy } = useCopy()
</script>
