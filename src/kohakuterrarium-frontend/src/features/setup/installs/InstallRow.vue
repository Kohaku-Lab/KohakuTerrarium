<template>
  <div class="px-4 py-3 flex flex-col gap-2" :data-control="`setup.way:program:${row.id}`" :data-test="`install-${row.id}`" :data-state="row.state">
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
      <span :class="STATE_ICONS[row.state]" class="shrink-0 kt-text-title" aria-hidden="true" />
      <span class="flex-1 min-w-[10rem] kt-text-body leading-5 text-warm-800 dark:text-warm-100" role="status">{{ row.text }}</span>
      <button v-if="row.state === 'installing'" type="button" :class="SECONDARY" :data-test="`install-stop-${row.id}`" @click="end">{{ t("kept.stop") }}</button>
      <button v-else-if="AGAIN.includes(row.state)" type="button" :class="PRIMARY" :data-test="`install-again-${row.id}`" @click="run(() => begin(row.id))">{{ t(row.state === "failed" ? "setup.tryAgain" : "kept.goOn") }}</button>
      <button v-else-if="goesOn" type="button" :class="PRIMARY" :data-control="row.state === 'sign_in' ? 'setup.keep.sign-in' : 'setup.installed'" :data-test="`install-next-${row.id}`" @click="goOn">{{ t(row.state === "sign_in" ? "kept.signIn" : "setup.goOn") }}</button>
    </div>
    <div v-if="part" class="h-1.5 rounded-full overflow-hidden bg-warm-200 dark:bg-warm-800" role="progressbar" :aria-label="row.name" :aria-valuenow="part" aria-valuemin="0" aria-valuemax="100"><div class="h-full rounded-full bg-iolite" :style="{ width: `${part}%` }" /></div>
    <p v-if="arrived" class="m-0 kt-text-caption text-warm-500">{{ arrived }}</p>
    <p v-if="row.fault" class="m-0 kt-text-caption leading-5 text-warm-500 [overflow-wrap:anywhere] select-text">{{ row.fault }}</p>
    <template v-if="row.problem">
      <p class="m-0 kt-text-caption leading-5 text-warm-600 dark:text-warm-300">{{ row.problem.cause.text }}</p>
      <p v-if="row.problem.detail" class="m-0 kt-text-caption leading-5 text-warm-500 [overflow-wrap:anywhere] select-text">{{ row.problem.detail }}</p>
    </template>
    <p v-if="error" :class="ERROR" role="alert">{{ error }}</p>
    <ProgramSignIn v-if="signing" :program="row.id" :name="row.name" @close="leave" @done="signedIn" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { ERROR, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import { STATE_ICONS } from "@/features/setup/installs/icons"
import { errorOf } from "@/features/setup/sessions"
import { keptAPI } from "@/state/connect/keptApi"
import { useInstalls } from "@/state/setup/installs"
import { useI18n } from "@/platform/i18n/i18n"
import { lazyView } from "@/platform/pageVersion/lazyView"

const ProgramSignIn = lazyView(() => import("@/features/setup/screen/sources/ProgramSignIn.vue"), { prefetch: false })

/**
 * One thing that KT installs: how far it is, and the one button that leads on. The login of a
 * program that KT keeps on this phone is asked for here; after it, `connect` goes on by itself.
 */
const props = defineProps({
  row: { type: Object, required: true },
  // Whether the page around it can carry out `connect`.
  goesOn: { type: Boolean, default: true },
})
/** `stopping` says true when the user stops it, and false when that did not work. */
const emit = defineEmits(["connect", "stopping"])

const AGAIN = ["waiting", "failed"]

const { t } = useI18n()
const { begin, stop } = useInstalls()
const error = ref("")
// A program that waits for its login does so again after the page was loaded anew.
const signing = ref(props.row.signing_in)

const megabytes = (bytes) => `${Math.round(bytes / 1e6)} MB`
const part = computed(() => (props.row.total ? Math.round((100 * props.row.done) / props.row.total) : 0))
const arrived = computed(() => {
  const { done, total } = props.row
  if (!done) return ""
  return total ? t("kept.arrived", { done: megabytes(done), total: megabytes(total) }) : t("kept.arrivedSome", { done: megabytes(done) })
})

async function run(work) {
  error.value = ""
  try {
    await work()
  } catch (err) {
    error.value = errorOf(err)
  }
}

// Said beforehand: a stopped row is gone at once.
async function end() {
  emit("stopping", true)
  await run(() => stop(props.row.id))
  if (error.value) emit("stopping", false)
}

function goOn() {
  if (props.row.state === "sign_in" && props.row.signs_in_here) signing.value = true
  else emit("connect", props.row.id)
}

function leave() {
  signing.value = false
  run(() => keptAPI.endSignIn(props.row.id))
}

function signedIn() {
  signing.value = false
  emit("connect", props.row.id)
}
</script>
