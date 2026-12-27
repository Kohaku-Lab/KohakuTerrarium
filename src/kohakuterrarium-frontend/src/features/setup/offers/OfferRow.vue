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
      <button v-if="here" type="button" :class="LINK" :data-test="`offer-look-${offer.package}`" @click="look">{{ offer.look }}</button>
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
import { errorOf } from "@/features/setup/sessions"
import { setupAPI } from "@/state/setup/setupApi"
import { openConnect } from "@/state/connect/openConnect"
import { useAuditStore } from "@/state/audit/audit"
import { useTabsStore } from "@/state/tabs/tabs"
import { useCopy } from "@/platform/clipboard/useCopy"
import { useI18n } from "@/platform/i18n/i18n"
import { lazyView } from "@/platform/pageVersion/lazyView"

const ProblemCard = lazyView(() => import("@/features/setup/screen/attempt/ProblemCard.vue"))

/**
 * One package KT recommends: what one gets, the press that installs it, and what came of
 * that. That of a program is installed where the program is connected. `mentioned` lets the
 * user put it away, or close it once it is installed. With `begin(package)` the installation is
 * only begun here and shown elsewhere.
 */
const props = defineProps({
  offer: { type: Object, required: true },
  mentioned: { type: Boolean, default: false },
  begin: { type: Function, default: null },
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

async function take() {
  if (props.offer.kind === "program") return openConnect("creature", props.offer.program)
  busy.value = true
  problem.value = null
  error.value = ""
  try {
    if (props.begin) return void (await props.begin(props.offer.package))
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
