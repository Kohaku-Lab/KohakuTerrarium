<template>
  <ProviderEntry :id="backend.name" :name="nameOf(backend, t)" :state="state" :note="arrived" :items="items">
    <template v-if="action" #action>
      <KButton size="sm" :aria-expanded="action.opens ? open : undefined" data-test="provider-next" @click="action.run">{{ action.label }}</KButton>
    </template>
    <div v-if="part" class="h-1.5 rounded-full overflow-hidden bg-warm-200 dark:bg-warm-800" role="progressbar" :aria-label="nameOf(backend, t)" :aria-valuenow="part" aria-valuemin="0" aria-valuemax="100"><div class="h-full rounded-full bg-iolite" :style="{ width: `${part}%` }" /></div>
    <p v-if="problem" class="m-0 kt-text-caption leading-5 text-warm-600 dark:text-warm-300">
      {{ problem.cause.text }}<span v-if="problem.detail" class="block text-warm-500 [overflow-wrap:anywhere] select-text">{{ problem.detail }}</span>
    </p>
    <p v-if="error" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light break-words" role="alert">{{ error }}</p>
    <ProgramSteps v-if="open && program" :source="program" :searching="searching" @search="search" />
    <ProgramSignIn v-if="signing" :program="backend.name" :name="nameOf(backend, t)" @close="leave" @done="signedIn" />
    <template v-if="plan.shown" #usage><PlanUsage v-bind="plan.shown" /></template>
  </ProviderEntry>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import PlanUsage from "@/features/settings/account/PlanUsage.vue"
import { nameOf } from "@/features/settings/providers/entries/names"
import { usePlanUsage } from "@/features/settings/providers/entries/usePlanUsage"
import ProviderEntry from "@/features/settings/providers/ProviderEntry.vue"
import ProgramSteps from "@/features/setup/screen/sources/ProgramSteps.vue"
import { errorOf } from "@/features/setup/sessions"
import { keptAPI } from "@/state/connect/keptApi"
import { useInstalls } from "@/state/setup/installs"
import { useTabsStore } from "@/state/tabs/tabs"
import { lazyView } from "@/platform/pageVersion/lazyView"
import { useI18n } from "@/platform/i18n/i18n"

const ProgramSignIn = lazyView(() => import("@/features/setup/screen/sources/ProgramSignIn.vue"), { prefetch: false })

/**
 * Claude Code or Antigravity as a provider of the machine `node`: a program with a login of its
 * own, `program` as the list of programs has it, null until that is read. `install` is what KT
 * still does or waits for after the user asked for the program (`useInstalls`), null when there is
 * nothing. What it needs is done in its row. Emits `search` after a sign-in, and `go-on` when a
 * model has to answer yet.
 */
const props = defineProps({
  backend: { type: Object, required: true },
  program: { type: Object, default: null },
  node: { type: String, required: true },
  install: { type: Object, default: null },
  load: { type: Function, required: true },
})
const emit = defineEmits(["search", "go-on"])

const { t } = useI18n()
const installs = useInstalls()
const open = ref(false)
const searching = ref(false)
const error = ref("")
// On a phone the program asks for its login in a window here, also after the page was loaded anew.
const signing = ref(Boolean(props.install?.signing_in))

const megabytes = (bytes) => `${Math.round(bytes / 1e6)} MB`
const part = computed(() => (props.install?.total ? Math.round((100 * props.install.done) / props.install.total) : 0))
const arrived = computed(() => {
  const { done, total } = props.install || {}
  if (!done) return ""
  return total ? `${megabytes(done)} / ${megabytes(total)}` : megabytes(done)
})
const problem = computed(() => props.install?.problem)
const signsInHere = computed(() => Boolean(props.install?.signs_in_here || props.program?.kept?.version))

const WORDS = {
  looking: ["busy", "providers.state.looking"],
  installing: ["busy", "providers.state.installing"],
  waiting: ["waits", "providers.state.unfinished"],
  failed: ["ended", "providers.state.failed"],
  absent: ["waits", "providers.state.absent"],
  sign_in: ["waits", "providers.state.signIn"],
  last: ["waits", "providers.state.last"],
  ready: ["ready", "providers.state.ready"],
}
const now = computed(() => {
  const { install, program } = props
  if (install && ["installing", "waiting", "failed"].includes(install.state)) return install.state
  if (!program) return install?.state === "sign_in" ? "sign_in" : "looking"
  if (program.here === false) return "absent"
  if (!program.usable) return "sign_in"
  return program.installs || install ? "last" : "ready"
})
const state = computed(() => {
  const [kind, words] = WORDS[now.value]
  return { kind, text: t(words) }
})

const plan = usePlanUsage(
  () => props.backend,
  () => props.node,
  () => Boolean(props.program?.usable),
  () => props.program,
)

const unfold = () => (open.value = !open.value)
const action = computed(() => {
  const { id } = props.install || {}
  switch (now.value) {
    case "installing":
      return { label: t("kept.stop"), run: () => run(() => installs.stop(id)) }
    case "waiting":
      return { label: t("kept.goOn"), run: () => run(() => installs.begin(id)) }
    case "failed":
      return { label: t("setup.tryAgain"), run: () => run(() => installs.begin(id)) }
    case "absent":
      return { label: t("providers.do.how"), opens: true, run: unfold }
    case "sign_in":
      if (signsInHere.value) return { label: t("settings.oauth.login"), run: () => (signing.value = true) }
      return { label: t("settings.oauth.login"), opens: true, run: unfold }
    case "last":
      return { label: t("providers.do.goOn"), run: () => emit("go-on") }
    default:
      return null
  }
})
const openLibrary = () => useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "installed" })
const items = computed(() => {
  const { program } = props
  const settled = program && ["ready", "last"].includes(now.value)
  return [plan.item, settled && { id: "steps", label: t(program.kept ? "providers.do.program" : "settings.oauth.relogin"), run: unfold }, program && !program.installs && { id: "package", label: t("providers.do.library"), run: openLibrary }]
})

async function run(work) {
  error.value = ""
  try {
    await work()
  } catch (err) {
    error.value = errorOf(err)
  }
}
async function search() {
  searching.value = true
  await Promise.all([props.load(), installs.look()])
  searching.value = false
}
function leave() {
  signing.value = false
  run(() => keptAPI.endSignIn(props.backend.name))
}
function signedIn() {
  signing.value = false
  installs.look()
  emit("search")
}
// It is signed in: the steps have nothing to say any more.
watch(
  () => props.program?.usable,
  (usable, before) => usable && before === false && (open.value = false),
)
</script>
