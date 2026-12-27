<template>
  <section ref="root" class="flex flex-col gap-3" data-test="connect-programs">
    <SitePicker :model-value="node" :label="t('programs.machine')" execution-target data-test="connect-machine" @update:model-value="node = $event" />
    <p v-if="loading && !rows.length" class="m-0 flex items-center gap-2 text-warm-500"><span class="i-carbon-circle-dash animate-spin" aria-hidden="true" />{{ t("programs.looking") }}</p>
    <div v-if="rows.length" class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
      <div v-for="row in rows" :key="row.id" :data-program="row.id" :data-test="`program-${row.id}`">
        <button type="button" class="w-full min-h-14 px-4 py-3 flex items-start gap-3 border-none bg-transparent text-left hover:bg-warm-200/60 dark:hover:bg-warm-800/60" :aria-expanded="open === row.id" :data-control="`program.pick:${row.id}`" @click="pick(row)">
          <span class="i-carbon-terminal mt-0.5 shrink-0 kt-text-title text-iolite" aria-hidden="true" />
          <span class="flex-1 min-w-0">
            <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ row.name }}</span>
            <span class="block kt-text-caption leading-5 text-warm-500 break-words">{{ row.about }}</span>
            <span class="block kt-text-caption leading-5 break-words" :class="row.usable && !row.asks_sign_in ? 'text-warm-700 dark:text-warm-300' : 'text-warm-500'" data-test="program-state">{{ row.detail }}</span>
          </span>
          <span :class="open === row.id ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" class="mt-1 shrink-0 text-warm-400" aria-hidden="true" />
        </button>

        <div v-if="open === row.id" class="px-4 pt-1 pb-4 flex flex-col items-start gap-3">
          <button v-if="row.asks_sign_in" type="button" :class="PRIMARY" data-control="program.sign-in" data-test="program-sign-in" @click="signing = true">{{ t("programs.signIn") }}</button>
          <template v-else-if="row.elsewhere">
            <p :class="HINT" class="whitespace-pre-line">{{ row.how }}</p>
            <button type="button" :class="PRIMARY" data-control="setup.elsewhere" data-test="program-elsewhere" @click="addServer">{{ row.button }}</button>
          </template>
          <AttemptCard v-else-if="attempt.request.value" class="w-full" :state="attempt.state" :request="attempt.request.value" :closable="Boolean(attempt.state.error)" @act="act" @cancel="forget" />
          <ProgramSteps v-else-if="!row.usable" :source="row" :searching="loading" @search="load" />
          <p v-else-if="working" class="m-0 flex items-center gap-2 text-warm-500" role="status"><span class="i-carbon-circle-dash animate-spin" aria-hidden="true" />{{ working }}</p>
          <ProblemCard v-else-if="problem" :problem="problem" class="w-full" @act="act" @copy="copy" />
          <template v-else-if="!prepared">
            <p v-if="row.terms" :class="HINT">{{ row.terms }}</p>
            <button type="button" :class="PRIMARY" data-control="program.use" data-test="program-use" @click="use(row)">{{ row.button || t("programs.use") }}</button>
          </template>
          <form v-else class="w-full flex flex-col gap-3" @submit.prevent="submit">
            <p v-if="connected" role="status" class="m-0 flex items-start gap-2" data-test="program-connected"><span class="i-carbon-checkmark-filled text-sage mt-0.5 shrink-0" aria-hidden="true" />{{ connected }}</p>
            <label class="flex flex-col gap-1">
              <span class="font-medium text-warm-600 dark:text-warm-300">{{ t("programs.model") }}</span>
              <select v-model="form.llm" :class="INPUT" :disabled="busy || !!rest" data-test="program-model">
                <option v-for="model in prepared.models" :key="model.id" :value="model.id">{{ model.name }}</option>
              </select>
            </label>
            <label class="flex flex-col gap-1">
              <span class="font-medium text-warm-600 dark:text-warm-300">{{ t("programs.name") }}</span>
              <input v-model="form.name" :class="INPUT" :disabled="busy || !!rest" data-test="program-name" />
              <span v-if="errors.name" class="kt-text-caption text-coral">{{ st(errors.name) }}</span>
            </label>
            <LocalPathField v-if="needsFolder" v-model="form.pwd" :label="t('programs.folder')" :browse-label="t('programs.browse')" :on-node="node" test-id="program-folder" />
            <button type="submit" :class="PRIMARY" class="self-start" :disabled="busy || !valid" data-control="program.add" data-test="program-add">{{ t(busy ? "programs.adding" : sessionId ? "programs.add" : "programs.begin") }}</button>
          </form>
          <KeptProgram v-if="row.kept && row.usable && !working && !attempt.request.value" :source="row" @search="load" />
          <button v-if="row.id === 'codex'" type="button" :class="LINK" class="-ml-1 text-left !whitespace-normal" data-test="program-itself" @click="$emit('itself')">{{ t("programs.itself") }}</button>
        </div>
      </div>
    </div>
    <p v-if="error" :class="ERROR" role="alert" data-test="program-error">{{ error }}</p>
    <CodexLoginModal :open="signing" :node="node" @close="signing = false" @done="signedIn" />
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from "vue"

import { ERROR, HINT, INPUT, LINK, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import SitePicker from "@/features/cluster/SitePicker.vue"
import { programsAPI } from "@/features/connect/programsApi"
import LocalPathField from "@/features/newSession/LocalPathField.vue"
import { buildAddPlan, emptyAddForm, joinedChannels, suggestName, validateAddForm } from "@/state/sessions/adding/addPlan"
import { errorText, runAddPlan } from "@/state/sessions/adding/runAddPlan"
import { visibleChannels } from "@/state/sessions/members/sessionChannels"
import { useV2T } from "@/platform/i18n/sessionTexts"
import CodexLoginModal from "@/features/settings/providers/CodexLoginModal.vue"
import AttemptCard from "@/features/setup/screen/attempt/AttemptCard.vue"
import ProblemCard from "@/features/setup/screen/attempt/ProblemCard.vue"
import { changed, requestFor } from "@/features/setup/screen/attempt/requests"
import { useAttempt } from "@/features/setup/screen/attempt/useAttempt"
import KeptProgram from "@/features/setup/screen/sources/KeptProgram.vue"
import ProgramSteps from "@/features/setup/screen/sources/ProgramSteps.vue"
import { lastWorkdir, rememberWorkdir } from "@/state/newSession/lastWorkdir"
import { useInstancesStore } from "@/state/sessions/instances"
import { useTabsStore } from "@/state/tabs/tabs"
import { configAPI } from "@/platform/api/api"
import { useAuthStore } from "@/platform/hosts/auth"
import { useCopy } from "@/platform/clipboard/useCopy"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * Claude Code, Codex or Antigravity as a creature that KT starts: which one is there and signed
 * in, what is missing, then its model and its name. It joins the session `sessionId`, or starts a
 * new one without it. `program` is unfolded from the start. One that is signed in and lacks its
 * package is finished by the attempt of setup: by itself after its sign-in or as `program`, else
 * at a press. Emits `added` with `{name}` once it is in the session, `opened` when a new
 * session is shown, and `itself` for Codex, which comes in from its own window instead.
 */
const props = defineProps({
  sessionId: { type: String, default: "" },
  program: { type: String, default: "" },
})
const emit = defineEmits(["added", "opened", "itself"])

const HOST = "_host"
const addServer = () => window.dispatchEvent(new CustomEvent("kt-open-host-picker", { detail: { page: "add" } }))
const { t, locale } = useI18n()
const st = useV2T()
const { copy } = useCopy()
const instances = useInstancesStore()
const auth = useAuthStore()

const node = ref(HOST)
const instance = ref(null)
const rows = ref([])
const loading = ref(false)
const error = ref("")
const open = ref(props.program)
const working = ref("")
const problem = ref(null)
const prepared = ref(null)
// What an attempt said when the program had answered.
const connected = ref("")
const attempt = useAttempt(onConnected)
const signing = ref(false)
const root = ref(null)
const busy = ref(false)
// The steps that are left after one failed, and what the earlier ones made.
const rest = ref(null)
const form = reactive({ name: "", llm: "", pwd: "" })

const home = computed(() => instance.value?.home_node || HOST)
const creatures = computed(() => (instance.value?.creatures || []).map((one) => one.name))
const channels = computed(() => visibleChannels(instance.value).map((one) => one.name))
const elsewhere = computed(() => Boolean(props.sessionId) && node.value !== home.value)
const needsFolder = computed(() => !props.sessionId || elsewhere.value)
const wanted = computed(() => {
  const base = { ...emptyAddForm("creature"), ...form, configPath: prepared.value?.creature || "" }
  if (elsewhere.value) base.machine = node.value
  return props.sessionId ? { ...base, ...joinedChannels(base, channels.value) } : base
})
const errors = computed(() => validateAddForm(wanted.value, { creatures: creatures.value, channels: channels.value }))
const valid = computed(() => !Object.keys(errors.value).length && form.llm && (!needsFolder.value || form.pwd.trim()))

let gone = false
let looked = 0
let asked = 0
onBeforeUnmount(() => (gone = true))

/** Read the programs of the chosen machine; an older answer does not replace a newer one. */
async function load() {
  const number = ++looked
  if (!node.value) return
  loading.value = true
  error.value = ""
  try {
    const found = await programsAPI.list(locale.value, node.value)
    if (number === looked) take(found)
  } catch (err) {
    if (number === looked) error.value = errorText(err)
  } finally {
    if (number === looked) loading.value = false
  }
}

const opened = () => rows.value.find((one) => one.id === open.value)

/** Show the rows; a program whose steps are done by now, or that was opened to be finished, goes on by itself. */
function take(found) {
  const first = !rows.value.length
  const before = opened()
  rows.value = found
  const now = opened()
  if (!now?.usable || now.asks_sign_in || attempt.request.value) return
  if (before?.usable === false || (first && now.installs)) finish(now)
}

/** Whether KT here may do all of it: install the package of `row`, ask the program and try a model. */
const mayFinish = (row) => Boolean(row.package) && node.value === HOST && auth.mayChangeHost

function finish(row) {
  forget()
  if (mayFinish(row)) attempt.run({ ...requestFor({ kind: "program", provider: row.id }), beside: true })
  else prepare()
}

const use = (row) => (row.installs ? finish(row) : prepare())

async function onConnected(event) {
  await prepare()
  if (prepared.value) connected.value = event.text.text
}

function forget() {
  ++asked
  attempt.cancel()
  attempt.request.value = null
  connected.value = ""
  working.value = ""
  problem.value = null
  prepared.value = null
  rest.value = null
  error.value = ""
}

function pick(row) {
  if (busy.value) return
  forget()
  open.value = open.value === row.id ? "" : row.id
}

async function prepare() {
  forget()
  const number = asked
  const row = opened()
  working.value = t(row.installs ? "programs.installing" : "programs.checking", { name: row.name, package: row.package })
  try {
    const found = await programsAPI.prepare(row.id, locale.value, node.value)
    if (gone || number !== asked) return
    if (found.problem) problem.value = found.problem
    else {
      prepared.value = found
      Object.assign(form, { llm: found.model, name: suggestName(row.id, creatures.value) })
      if (needsFolder.value) await suggestFolder()
    }
  } catch (err) {
    if (number === asked) error.value = errorText(err)
  } finally {
    if (number === asked) working.value = ""
  }
  if (row.installs) load()
}

function act(action, value, given) {
  const { request } = attempt
  if (request.value && ["retry", "choose_model"].includes(action)) attempt.run(changed(request.value, action, value, given))
  else if (action === "retry") prepare()
  else if (action === "sign_in") signing.value = true
  else if (action === "sign_in_here") {
    forget()
    load()
  } else pick({ id: open.value })
}

async function signedIn() {
  signing.value = false
  await load()
  if (open.value) prepare()
}

async function suggestFolder() {
  form.pwd = lastWorkdir(node.value)
  if (form.pwd) return
  try {
    const info = await configAPI.getServerInfo({ onNode: node.value })
    form.pwd ||= info?.workdir || info?.cwd || ""
  } catch {
    /* the field stays editable */
  }
}

async function submit() {
  if (busy.value || !valid.value) return
  busy.value = true
  error.value = ""
  try {
    if (props.sessionId) await join()
    else await begin()
    if (needsFolder.value) rememberWorkdir(node.value, form.pwd.trim())
  } catch (err) {
    error.value = errorText(err)
  } finally {
    busy.value = false
  }
}

async function join() {
  const steps = rest.value?.steps || buildAddPlan(wanted.value, creatures.value)
  try {
    await runAddPlan(props.sessionId, steps, undefined, rest.value || {})
  } catch (failed) {
    const { index = 0, createdId, startedIn } = failed
    if (index || rest.value) rest.value = { steps: steps.slice(index), createdId, startedIn }
    throw failed.error || failed
  }
  emit("added", { name: form.name.trim() })
}

async function begin() {
  await useTabsStore().createSession({
    kind: "creature",
    configPath: prepared.value.creature,
    pwd: form.pwd.trim(),
    name: form.name.trim(),
    nameSuggested: true,
    llm: form.llm,
    onNode: node.value,
  })
  emit("opened")
}

watch(
  () => props.sessionId,
  async (id) => {
    if (prepared.value || rest.value) forget()
    instance.value = null
    if (id) {
      const known = instances.list.find((one) => one.id === id)
      const found = known || (await instances.peek(id).catch(() => null))
      if (gone || id !== props.sessionId) return
      instance.value = found
    }
    node.value = home.value
  },
  { immediate: true },
)
watch(
  node,
  (_, before) => {
    forget()
    if (before) open.value = ""
    rows.value = []
    load()
  },
  { immediate: true },
)
watch(locale, load)
useServerChanged(["settings", "packages"], () => busy.value || load())
// What a press opened is in view.
watch([open, rows, problem, prepared, working, () => attempt.state.problem], async () => {
  await nextTick()
  const row = root.value?.querySelector(`[data-program="${open.value}"]`)
  row?.scrollIntoView?.({ block: "nearest" })
})
</script>
