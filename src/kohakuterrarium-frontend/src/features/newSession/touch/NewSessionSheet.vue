<template>
  <WhoSheet v-if="page === 'who'" :kind="kind" :picked="configPath" :on-node="onNode" @close="close" @back="page = ''" @pick="pickWho" />
  <FolderSheet v-else-if="page === 'folder'" :initial="pwd" :projects="nodeProjects" :node="filesNode" @close="close" @back="page = ''" @pick="pickFolder" />
  <AttachSheet v-else-if="page === 'attach'" :depth="2" @close="close" @back="page = ''" @files="attachFiles" />
  <AppSheet v-else :title="t('lab.new.title')" test-id="new-session-sheet" @close="close">
    <div class="px-3 pt-3">
      <VoiceLine class="mb-1.5" :voice="voice" />
      <ChatComposer ref="composerEl" v-model="text" v-model:attachments="attachments" compact-mode host-attach managed-submit :show-context-actions="false" :disabled="starting" :placeholder="begin?.message || t('touch.new.what')" :labels="labels" :attachment-transform="namePastedFile" @attach="open('attach')" @submit="start" @error="(e) => ElMessage.error(attachmentErrorText(e, t))">
        <template #toolbar><VoiceButton :voice="voice" class="w-11 h-11 flex items-center justify-center rounded-md text-warm-500" :disabled="starting" /><span class="flex-1" /></template>
        <template #attachment-icon="{ attachment }"><AttachmentMark :attachment="attachment" /></template>
        <template #attachments-note><GivenNotes :attachments="attachments" /></template>
        <template #remove-icon><span class="i-carbon-close" /></template>
        <template #more-icon><span class="i-carbon-add" /></template>
        <template #send-icon><span :class="starting ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-send points-right'" /></template>
      </ChatComposer>
      <p v-if="error" class="m-0 pt-2 px-1 text-sm text-coral-shadow dark:text-coral-light break-words" role="alert" data-test="new-error">{{ error }}</p>
    </div>

    <ChipRow :title="t('touch.new.who')" :chips="who" :picked="configPath" :more="t('touch.new.all')" :empty="loading ? t('touch.session.loading') : t('touch.new.pickWho')" :disabled="starting" test-id="new-who" @pick="pickWho" @more="open('who')" />
    <GoneLine v-if="gone" :path="gone" :now="configPath" class="px-4 pt-2" />
    <ChipRow :title="t('touch.new.where')" :chips="folders" :picked="pwd" :more="t('touch.new.folder')" :empty="practising ? '' : t(begin ? 'touch.new.pickFolder' : 'touch.session.loading')" :disabled="starting" test-id="new-where" @pick="(chip) => setPwd(chip.path)" @more="open('folder')" />
    <div v-if="begin" class="px-4 pt-2 flex flex-col gap-3">
      <BeginFolder :practice="begin.practice" :picked="pwd" :disabled="starting" @pick="setPwd" />
      <component :is="begin.waiting" v-if="waits" :name="begin.waits" @here="fetching = false" @gone="$emit('close')" />
    </div>
    <div class="px-4 pt-3 flex flex-col gap-3">
      <WorksAtField :node="onNode" :place="place" :label="t('worksAt.title')" :disabled="starting" @chosen="workAt" @gone="onNode = ''" @left="$emit('close')" />
      <PackageTools v-model="packageTools" :tools="packageNames" :disabled="starting" />
    </div>

    <div class="kt-v2-line mt-3 border-t">
      <label v-if="naming" class="min-h-[52px] flex items-center gap-3 px-4">
        <span class="shrink-0 text-sm text-warm-600 dark:text-warm-400">{{ t("lab.new.name") }}</span>
        <input ref="nameEl" v-model="name" class="kt-v2-edge kt-v2-panel flex-1 min-w-0 h-11 px-3 rounded-xl border text-base text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite" :placeholder="namePlaceholder" :disabled="starting" data-test="new-name" />
      </label>
      <button v-else type="button" :class="ROW" :disabled="starting" data-test="new-name-row" @click="rename">
        <span class="i-carbon-edit text-[17px] text-warm-500 shrink-0" /><span class="shrink-0">{{ t("lab.new.name") }}</span
        ><span class="flex-1 min-w-0 truncate text-right font-mono text-[13px] text-warm-500">{{ name.trim() || namePlaceholder }}</span>
      </button>
      <button v-if="!text.trim() && !attachments.length" type="button" class="kt-v2-line border-x-0 border-b-0 border-t" :class="ROW" :disabled="starting || waits" data-test="new-empty" @click="start"><span class="i-carbon-chat text-[17px] text-warm-500 shrink-0" />{{ t(starting ? "lab.new.starting" : "touch.new.empty") }}</button>
    </div>
  </AppSheet>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed, nextTick, onMounted, ref, watch } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { quickStarts } from "@/features/newSession/quickStarts"
import GivenNotes from "@/features/chat/composer/GivenNotes.vue"
import { attachmentErrorText, namePastedFile } from "@/features/chat/composer/chatAttachments"
import AttachmentMark from "@/features/chat/composer/AttachmentMark.vue"
import AttachSheet from "@/features/chat/composer/AttachSheet.vue"
import { leaveFirstMessage } from "@/state/newSession/firstMessage"
import { lastConfig } from "@/state/newSession/lastConfig"
import BeginFolder from "@/features/newSession/BeginFolder.vue"
import GoneLine from "@/features/newSession/GoneLine.vue"
import ChipRow from "@/features/newSession/touch/ChipRow.vue"
import FolderSheet from "@/features/files/choosing/FolderSheet.vue"
import WhoSheet from "@/features/newSession/touch/WhoSheet.vue"
import { folderChips, whoChips } from "@/features/newSession/touch/choices"
import { useNewSession } from "@/features/newSession/useNewSession"
import PackageTools from "@/features/worksAt/PackageTools.vue"
import WorksAtField from "@/features/worksAt/WorksAtField.vue"
import { configAPI, sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import ChatComposer from "@/features/chat/composer/ChatComposer.vue"
import VoiceButton from "@/features/voice/hearing/VoiceButton.vue"
import VoiceLine from "@/features/voice/hearing/VoiceLine.vue"
import { useVoiceBox } from "@/features/voice/hearing/useVoiceBox"
import { baseName } from "@/design/format/paths"

/**
 * A new session on a phone starts with what it should do. Whom to ask and in
 * which folder are chips, set to the last used; the name is made up. The text
 * becomes the first message of the chat that opens, and is kept as a draft
 * until then. `started` fires once the session runs with `{ id, opened }`.
 */
const props = defineProps({
  mode: { type: String, default: "creature" },
  initialConfig: { type: String, default: "" },
  initialPwd: { type: String, default: "" },
  initialNode: { type: String, default: "_host" },
  /** `{text, attachments}` from another app: they stand before what was typed here earlier. */
  given: { type: Object, default: null },
  begin: { type: Object, default: null },
})
const emit = defineEmits(["close", "started"])

const DRAFT_KEY = "kt.newSession.draft"
const ROW = "w-full min-h-[52px] flex items-center gap-3 px-4 text-left text-[15.5px] text-warm-800 dark:text-warm-100 active:bg-warm-200/60 dark:active:bg-warm-800 disabled:opacity-50"

const { t } = useI18n()
const session = useNewSession({ mode: props.mode, config: props.initialConfig, pwd: props.initialPwd, node: props.initialNode, begin: props.begin })
const { mode: kind, name, namePlaceholder, onNode, place, filesNode, workAt, packageNames, packageTools, pwd, nodeProjects, configPath, starting, error, gone, canSubmit, choose, setPwd } = session

const page = ref("")
// The creature comes with a package that KT is still fetching.
const fetching = ref(Boolean(props.begin?.waits))
const waits = computed(() => fetching.value && configPath.value === props.initialConfig)
const text = ref([props.given?.text, readLocalPref(DRAFT_KEY)].filter(Boolean).join("\n\n"))
const wasSpoken = ref(false)
const attachments = ref([...(props.given?.attachments || [])])
const naming = ref(false)
const composerEl = ref(null)
const nameEl = ref(null)
const recent = ref([])
const starts = computed(() => quickStarts(recent.value, 4, onNode.value))
const catalog = ref([])
const loading = ref(true)
const preset = ref("")

const voice = useVoiceBox({ text, box: () => composerEl.value?.textarea, place: DRAFT_KEY, names: () => ({ names: [name.value, baseName(pwd.value || "")], folder: pwd.value || "" }) })
watch(voice.done, (done) => done && (wasSpoken.value = true))
watch(text, (now) => now.trim() || (wasSpoken.value = false))

const labels = computed(() => ({
  attach: t("touch.attach.title"),
  message: t("touch.new.what"),
  removeAttachment: t("common.remove"),
  send: t("lab.new.start"),
}))

const who = computed(() =>
  whoChips({
    picked: configPath.value ? { configPath: configPath.value, kind: kind.value } : null,
    last: lastConfig(onNode.value),
    starts: starts.value.filter((one) => one.configPath !== gone.value),
    catalog: catalog.value,
  }).map((chip) => ({ ...chip, key: chip.configPath, icon: chip.kind === "terrarium" ? "i-carbon-network-4" : "i-carbon-bot" })),
)
// The practice folder has a row of its own.
const practising = computed(() => Boolean(props.begin) && pwd.value === props.begin.practice)
const folders = computed(() => folderChips({ picked: practising.value ? "" : pwd.value, preset: preset.value, projects: nodeProjects.value }).map((chip) => ({ ...chip, key: chip.path, icon: "i-carbon-folder" })))

watch(text, (value) => writeLocalPref(DRAFT_KEY, value || null))
// The folder the machine starts with stays on offer after another one is picked.
watch(
  [filesNode, pwd],
  ([node, path], [before] = []) => {
    if (node !== before) preset.value = ""
    preset.value ||= practising.value ? "" : path
  },
  { immediate: true },
)
// Whoever is first on offer is the preset, until someone is picked.
watch(
  who,
  (chips) => {
    if (!configPath.value && chips.length) choose(chips[0])
  },
  { immediate: true },
)

function pickWho(chosen) {
  page.value = ""
  choose(chosen)
}

function pickFolder(path) {
  page.value = ""
  setPwd(path)
}

async function attachFiles(files, kind) {
  page.value = ""
  await nextTick()
  composerEl.value?.addFiles(files, kind)
}

function open(next) {
  document.activeElement?.blur?.()
  page.value = next
}

async function rename() {
  naming.value = true
  await nextTick()
  nameEl.value?.focus()
}

const forgetDraft = () => writeLocalPref(DRAFT_KEY, null)

async function start() {
  if (starting.value || waits.value) return
  if (!configPath.value) return open("who")
  if (!pwd.value.trim() && !place.value) return open("folder")
  if (!canSubmit.value) error.value = t("touch.new.pickSite")
  const message = { text: text.value, spoken: wasSpoken.value, attachments: attachments.value, onTaken: forgetDraft }
  const id = await session.start("chat")
  if (id == null) return
  leaveFirstMessage(id, message)
  emit("started", { id, opened: true })
  emit("close")
}

function close() {
  if (!starting.value) emit("close")
}

async function loadChoices() {
  try {
    const data = await sessionAPI.list({ limit: 12, sort: "last_active", gems: false, hidden: false })
    recent.value = data?.sessions || []
  } catch {
    /* the catalog still offers some */
  }
  await loadCatalog()
}

/** What the machine has, for one that nothing was started on yet. */
async function loadCatalog() {
  const node = onNode.value
  catalog.value = []
  loading.value = true
  try {
    const found = node && !who.value.length ? await configAPI.listCreatures({ onNode: node }) : []
    if (node === onNode.value) catalog.value = found || []
  } catch {
    /* "All" says what went wrong */
  }
  if (node === onNode.value) loading.value = false
}
watch(onNode, loadCatalog)
useServerChanged(["packages"], loadCatalog)
onMounted(() => {
  composerEl.value?.focus?.()
  loadChoices()
})
</script>

<style scoped src="@/features/chat/composer/composer-look.css"></style>
