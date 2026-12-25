<template>
  <div class="px-4 py-3 flex flex-wrap items-start gap-x-3 gap-y-2" :data-test="`offer-${offer.package}`">
    <span :class="ICONS[offer.kind] || 'i-carbon-cube'" class="mt-0.5 shrink-0 kt-text-title text-iolite" aria-hidden="true" />
    <div class="flex-1 min-w-0 basis-56">
      <p class="m-0 kt-text-body font-medium text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]">
        {{ offer.title }}<code v-if="!offer.title.includes(offer.package)" class="ml-2 font-mono font-normal kt-text-code text-warm-500 whitespace-nowrap">{{ offer.package }}</code>
      </p>
      <p class="m-0 kt-text-caption leading-5 text-warm-500">{{ offer.detail }}</p>
      <p v-if="here || offer.state === 'ready'" role="status" class="m-0 mt-0.5 flex items-start gap-1.5 kt-text-caption leading-5 text-warm-700 dark:text-warm-200" :data-test="`offer-state-${offer.package}`"><span v-if="here" class="i-carbon-checkmark-filled text-sage mt-0.5 shrink-0" aria-hidden="true" />{{ taken ? taken.done : offer.state_text }}</p>
    </div>
    <div class="ml-auto flex items-center gap-1">
      <template v-if="here">
        <button v-if="offer.kind === 'program' && !connected" type="button" :class="PRIMARY" :data-test="`offer-connect-${offer.package}`" @click="connectModel()">{{ t("setup.connect") }}</button>
        <button v-else type="button" :class="LINK" :data-test="`offer-look-${offer.package}`" @click="look">{{ offer.look }}</button>
      </template>
      <button v-else type="button" :class="PRIMARY" :disabled="busy" :aria-label="`${offer.button}: ${offer.package}`" :data-test="`offer-take-${offer.package}`" @click="take"><span v-if="busy" class="i-carbon-circle-dash animate-spin" aria-hidden="true" />{{ offer.button }}</button>
      <button v-if="mentioned && !busy" type="button" class="min-h-11 sm:min-h-9 px-2 rounded-lg border-none bg-transparent kt-text-body whitespace-nowrap text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :data-test="`offer-away-${offer.package}`" @click="$emit('away')">{{ taken ? t("common.close") : offer.away }}</button>
    </div>
    <ProblemCard v-if="problem" class="basis-full" :problem="problem" @act="solve" @copy="copy" />
    <p v-if="error" class="basis-full" :class="ERROR" role="alert">{{ error }}</p>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { ERROR, LINK, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import ProblemCard from "@/features/setup/screen/ProblemCard.vue"
import { errorOf } from "@/features/setup/sessions"
import { setupAPI } from "@/features/setup/setupApi"
import { connectModel, setup } from "@/features/setup/state"
import { useAuditStore } from "@/features/settings/audit/audit"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useCopy } from "@/platform/clipboard/useCopy"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One package KT recommends: what one gets, the press that installs it, and what came of
 * that. `mentioned` lets the user put it away, or close it once it is installed.
 */
const props = defineProps({
  offer: { type: Object, required: true },
  mentioned: { type: Boolean, default: false },
})
const emit = defineEmits(["taken", "away"])

const ICONS = { starter: "i-carbon-bot", program: "i-carbon-terminal" }

const { t } = useI18n()
const { copy } = useCopy()
const busy = ref(false)
const taken = ref(null)
const problem = ref(null)
const error = ref("")
const here = computed(() => Boolean(taken.value) || props.offer.state === "installed")
// Unknown counts as connected: a view that was not loaded belongs to a KT that was set up.
const connected = computed(() => setup.view?.connected !== false)

async function take() {
  busy.value = true
  problem.value = null
  error.value = ""
  try {
    const answer = await setupAPI.take(props.offer.package)
    // There is no other way to a package.
    problem.value = answer.problem && { ...answer.problem, actions: answer.problem.actions.filter((one) => one.id !== "other_way") }
    taken.value = answer.offer
    if (!answer.offer) return
    emit("taken", answer.offer)
    void useAuditStore().accept("packages.full_access")
  } catch (err) {
    error.value = errorOf(err)
  } finally {
    busy.value = false
  }
}

function solve(action) {
  problem.value = null
  if (action === "retry") void take()
}

const look = () => useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "installed" })
</script>
