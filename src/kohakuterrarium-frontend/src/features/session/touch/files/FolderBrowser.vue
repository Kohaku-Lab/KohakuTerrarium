<template>
  <div class="flex flex-col" data-test="folder-browser">
    <div class="kt-v2-line shrink-0 flex items-center gap-2 px-3.5 py-2 border-b">
      <button type="button" :class="ACTION" class="!h-11 disabled:opacity-40" :disabled="!canGoUp" :aria-label="t('touch.new.up')" data-test="folder-up" @click="up"><span class="i-carbon-arrow-up text-lg" /></button>
      <span class="flex-1 min-w-0 truncate text-left font-mono text-[13.5px] text-warm-700 dark:text-warm-300" dir="rtl" data-test="folder-here"
        ><bdi>{{ signsShown(hereName) }}</bdi></span
      >
      <button v-if="editable && folder && here" type="button" :class="ACTION" class="!h-11" :aria-label="v2t('ws.file.add')" aria-haspopup="menu" data-test="folder-add" @click="acting = top"><span class="i-carbon-add text-xl" /></button>
    </div>
    <div ref="listEl" v-text-place="'files'" :style="textZoom('files')" class="flex-1 min-h-0 overflow-y-auto overscroll-contain pb-4" :aria-busy="loading">
      <div v-if="entries.length > MANY" class="px-3.5 pt-3"><input v-model="filter" class="kt-v2-edge kt-v2-panel w-full h-11 px-3 rounded-xl border text-base text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite" :placeholder="t('touch.files.filter')" :aria-label="t('touch.files.filter')" autocapitalize="off" autocomplete="off" autocorrect="off" spellcheck="false" data-test="folder-filter" /></div>
      <p v-if="error" :class="NOTE" class="!text-coral-shadow dark:!text-coral-light break-words" role="alert">{{ error }}</p>
      <p v-else-if="loading && !entries.length" :class="NOTE">{{ t("touch.session.loading") }}</p>
      <p v-else-if="!found.length" :class="NOTE">{{ t("touch.files.nothingHere") }}</p>
      <div v-for="entry in found.slice(0, MAX)" :key="entry.key || entry.path" class="kt-row kt-v2-line flex items-center border-b">
        <button type="button" :class="ROW" class="!w-auto flex-1 min-w-0 !border-b-0" :data-test="`entry-${entry.name}`" @click="open(entry)">
          <span class="text-[17px] shrink-0" :class="entry.type === 'directory' ? 'i-carbon-folder text-amber' : 'i-carbon-document text-warm-500'" />
          <span class="flex-1 min-w-0 break-words text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100">{{ signsShown(entry.name) }}</span>
          <span v-if="entry.type === 'directory'" class="i-carbon-chevron-right text-warm-400 shrink-0" />
        </button>
        <button v-if="editable && !entry.folder" type="button" :class="ACTION" class="mr-1" :aria-label="t('touch.files.actionsFor', { name: signsShown(entry.name) })" aria-haspopup="menu" :data-test="`more-${entry.name}`" @click="acting = entry"><span class="i-carbon-overflow-menu-vertical text-lg" /></button>
      </div>
      <p v-if="found.length > MAX" :class="NOTE">{{ t("touch.files.more", { n: MAX }) }}</p>
    </div>
    <p v-if="files.progress.value" class="kt-v2-panel kt-v2-line shrink-0 m-0 px-4 pt-2.5 pb-[max(0.625rem,env(safe-area-inset-bottom))] border-t truncate text-[13px] text-warm-600 dark:text-warm-400" role="status">{{ files.progress.value }}</p>
    <input v-if="editable" ref="pickerEl" type="file" multiple class="hidden" data-test="folder-picker" @change="onPicked" @cancel="onPicked" />
    <AppSheet v-if="acting" :title="acting.name" test-id="folder-sheet" @close="acting = null">
      <button v-for="row in rows" :key="row.id" type="button" :class="[ROW, row.danger ? '!text-coral-shadow dark:!text-coral-light' : 'text-warm-800 dark:text-warm-100']" class="text-[15.5px]" :data-test="`folder-do-${row.id}`" @click="act(row.id)"><span :class="row.icon" class="text-lg shrink-0" />{{ row.label }}</button>
    </AppSheet>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, nextTick, ref, watch } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { baseName } from "@/features/files/languageOf"
import { sortedChildren } from "@/features/session/model/workspace/treeRows"
import { fullPath, pathBelow, pathKey } from "@/features/files/paths"
import { ACTION, NOTE, ROW } from "@/features/session/touch/files/look"
import { useFileActions } from "@/features/session/workspace/useFileActions"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { THIS_SERVER, filesAt } from "@/features/files/filesAt"
import { isInPhoneFiles, openPhoneFiles } from "@/features/files/phoneFiles"
import { useI18n } from "@/platform/i18n/i18n"
import { textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"

/**
 * The files of the `folders` creatures work in, one folder at a time; it does
 * not lead out of them. `open` gives `{ path, folder }` of the tapped file.
 * With `editable`, files and folders can be added, renamed, downloaded and
 * deleted; `changed` follows a change.
 */
const props = defineProps({
  folders: { type: Array, required: true },
  editable: { type: Boolean, default: false },
})
const emit = defineEmits(["open", "changed"])

const MANY = 30
const MAX = 400

const { t } = useI18n()
const v2t = useV2T()
const folder = ref(null)
const here = ref("")
const entries = ref([])
const filter = ref("")
const loading = ref(false)
const error = ref("")
const listEl = ref(null)
// The shown folder as the server names it.
const top = ref(null)
// The folder or file whose actions are open.
const acting = ref(null)
const pickerEl = ref(null)
let answerPicked = null
let request = 0

const known = computed(() => props.folders.filter((f) => f.pwd))
const atTop = computed(() => !!folder.value && pathKey(here.value) === pathKey(fullPath("", folder.value.pwd)))
const canGoUp = computed(() => !!folder.value && (!atTop.value || known.value.length > 1))
const hereName = computed(() => {
  if (!folder.value) return ""
  const name = baseName(folder.value.pwd)
  return atTop.value ? name : `${name}/${pathBelow(folder.value.pwd, here.value)}`
})
const found = computed(() => {
  const words = filter.value.trim().toLowerCase()
  return words ? entries.value.filter((entry) => entry.name.toLowerCase().includes(words)) : entries.value
})

async function show(path, { keep = false } = {}) {
  const mine = ++request
  loading.value = true
  error.value = ""
  try {
    const node = await filesAt(folder.value.node).getTree(path, 1)
    if (mine !== request) return
    here.value = fullPath("", path)
    top.value = { ...node, path, name: baseName(path), type: "directory" }
    entries.value = sortedChildren(node)
    if (keep) return
    filter.value = ""
    await nextTick()
    if (listEl.value) listEl.value.scrollTop = 0
  } catch (err) {
    if (mine === request) error.value = apiErrorDetail(err)
  } finally {
    if (mine === request) loading.value = false
  }
}

/** The work folders themselves, when there are several. */
function showFolders() {
  request += 1
  folder.value = null
  loading.value = false
  error.value = ""
  filter.value = ""
  const machines = new Set(known.value.map((f) => f.node)).size
  entries.value = known.value.map((f) => ({ key: `${f.node}:${f.pwd}`, name: machines > 1 && f.node !== THIS_SERVER ? `${f.node}: ${f.pwd}` : f.pwd, path: f.pwd, type: "directory", folder: f }))
}

function open(entry) {
  if (entry.folder) folder.value = entry.folder
  if (entry.type === "directory") void show(entry.path)
  else emit("open", { path: fullPath("", entry.path), folder: folder.value })
}

function up() {
  if (atTop.value) showFolders()
  else void show(here.value.slice(0, here.value.lastIndexOf("/")))
}

const files = useFileActions({
  node: () => folder.value?.node,
  opens: false,
  pickFiles,
  changed: async () => {
    emit("changed")
    if (folder.value) await show(top.value.path, { keep: true })
  },
})
const OWN = ["download", "rename", "delete"]
const IN_FILES = "phone-files"
const rows = computed(() => {
  const items = files.menuItems(acting.value, top.value.path)
  const shown = acting.value === top.value ? items : items.filter((item) => OWN.includes(item.id))
  if (folder.value.node !== THIS_SERVER || !isInPhoneFiles(acting.value.path)) return shown
  return [...shown, { id: IN_FILES, icon: "i-carbon-folder", label: t("phoneFiles.open") }]
})

function act(id) {
  const entry = acting.value
  acting.value = null
  if (id === IN_FILES) openPhoneFiles(t, entry.path)
  else void files.run(id, entry)
}

function pickFiles() {
  answerPicked?.([])
  pickerEl.value.value = ""
  return new Promise((resolve) => {
    answerPicked = resolve
    pickerEl.value.click()
  })
}

function onPicked() {
  answerPicked?.([...pickerEl.value.files])
  answerPicked = null
}

watch(
  () => known.value.map((f) => `${f.node}:${f.pwd}`).join("\n"),
  () => {
    if (known.value.length > 1) return showFolders()
    folder.value = known.value[0] || null
    if (folder.value) void show(folder.value.pwd)
  },
  { immediate: true },
)
</script>
