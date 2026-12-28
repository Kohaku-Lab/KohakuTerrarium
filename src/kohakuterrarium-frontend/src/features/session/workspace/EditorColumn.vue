<template>
  <div v-text-place="'fileText'" class="h-full min-w-0 min-h-0 flex flex-col" data-test="v2-editor-column">
    <div class="h-9 shrink-0 flex items-center gap-0.5 px-2 border-b kt-v2-line">
      <div ref="tabsEl" class="flex-1 min-w-0 flex items-center gap-0.5 overflow-x-auto scrollbar-none" @wheel="wheelAlong">
        <button v-for="path in editor.openFilePaths" :key="path" class="group flex items-center gap-1.5 h-7 px-2.5 rounded-md kt-text-body shrink-0 max-w-48" :class="!activeExtra && editor.activeFilePath === path ? 'bg-warm-100 dark:bg-warm-800 text-warm-800 dark:text-warm-100' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :title="signsShown(path)" :aria-pressed="!activeExtra && editor.activeFilePath === path" @click="selectFile(path)">
          <span v-if="editor.openFiles[path]?.dirty" class="w-1.5 h-1.5 rounded-full bg-amber shrink-0" />
          <span class="truncate">{{ signsShown(baseName(path)) }}</span>
          <SiteChip v-if="isElsewhere(editor.openFiles[path]?.node)" :node-id="editor.openFiles[path].node" always-show />
          <span class="i-carbon-close kt-text-caption text-warm-400 opacity-0 group-hover:opacity-100 hover:text-warm-700" :title="t('close')" @click.stop="closeFile(path)" />
        </button>
        <button v-for="d in extras" :key="d.id" class="group flex items-center gap-1.5 h-7 px-2.5 rounded-md kt-text-body shrink-0 max-w-48" :class="activeExtra === d.id ? 'bg-iolite/10 text-iolite dark:text-iolite-light' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :title="signsShown(d.path)" :aria-pressed="activeExtra === d.id" @click="activeExtra = d.id">
          <span class="shrink-0" :class="d.file ? (fileKind(d.path) === 'image' ? 'i-carbon-image' : 'i-carbon-document') : 'i-carbon-compare'" />
          <span class="truncate">{{ signsShown(baseName(d.path)) }}</span>
          <SiteChip v-if="isElsewhere(d.node)" :node-id="d.node" always-show />
          <span class="i-carbon-close kt-text-caption text-warm-400 opacity-0 group-hover:opacity-100 hover:text-warm-700" :title="t('close')" @click.stop="closeExtra(d.id)" />
        </button>
      </div>
      <template v-if="!activeExtra && editor.activeFile">
        <button v-for="view in availableViews" :key="view.key" class="h-6 px-2 rounded kt-text-body flex items-center gap-1 shrink-0" :class="activeView?.key === view.key ? 'bg-iolite/15 text-iolite' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :title="view.label" :data-test="`ext-file-view-${view.id}`" @click="toggleView(view)"><span :class="view.icon" />{{ view.label }}</button>
        <button v-if="isMarkdown" class="h-6 px-2 rounded kt-text-body flex items-center gap-1 shrink-0" :class="richMarkdown ? 'bg-iolite/15 text-iolite' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" @click="toggleRich"><span :class="richMarkdown ? 'i-carbon-document' : 'i-carbon-code'" />{{ richMarkdown ? t("ws.rich") : t("ws.code") }}</button>
        <button v-if="openRow" class="h-6 px-2 rounded kt-text-body flex items-center gap-1 shrink-0 text-warm-500 hover:text-warm-800 dark:hover:text-warm-200" :title="t('ws.toDiff')" data-test="ws-to-diff" @click="showChange({ ...openRow, node: fileShown.node })"><span class="i-carbon-compare" />{{ t("ws.diff") }}</button>
        <button v-if="editor.activeFile.dirty" class="h-6 px-2 rounded kt-text-body text-warm-500 hover:text-warm-800 dark:hover:text-warm-200 shrink-0" @click="editor.revertFile(editor.activeFilePath)">{{ t("ws.revert") }}</button>
        <button class="h-6 px-2.5 rounded kt-text-body bg-iolite text-white disabled:opacity-40 shrink-0" :disabled="!editor.activeFile.dirty" @click="editor.saveFile(editor.activeFilePath)">{{ t("ws.save") }}</button>
      </template>
      <template v-else-if="currentDiff">
        <PathText class="kt-text-caption text-warm-400 font-mono" :class="currentDiff.creature ? 'max-w-48' : 'max-w-72'" :path="shownPath" :title="currentDiff.path" />
        <button v-if="currentDiff.creature && openRow?.status !== 'deleted'" class="h-6 px-2 rounded kt-text-body flex items-center gap-1 shrink-0 text-warm-500 hover:text-warm-800 dark:hover:text-warm-200" :title="it('touch.files.whole')" data-test="ws-to-file" @click="openFile(currentDiff.path, currentDiff.node)"><span class="i-carbon-document" />{{ t("ws.file") }}</button>
      </template>
      <TextSizeButton v-if="currentDiff || (!activeExtra && editor.activeFile)" place="fileText" class="w-7 h-7 rounded-md kt-text-body text-warm-500 hover:text-warm-800 dark:hover:text-warm-200" />
    </div>

    <div v-if="!activeExtra && editor.activeFile?.saveError" class="kt-v2-line shrink-0 flex items-center gap-2 px-3 py-1.5 border-b kt-text-caption text-coral" role="alert">
      <span class="i-carbon-warning-alt shrink-0" />
      <span class="flex-1 min-w-0 truncate">{{ t("ws.saveFailed", { error: editor.activeFile.saveError }) }}</span>
    </div>
    <div v-if="!activeExtra && editor.activeFile?.conflict" class="kt-v2-line shrink-0 flex items-center gap-2 px-3 py-1.5 border-b kt-text-caption bg-amber/10 text-amber-shadow dark:text-amber-light" role="alert">
      <span class="i-carbon-warning-alt shrink-0" />
      <span class="flex-1 min-w-0">{{ t("ws.conflict") }}</span>
      <button class="shrink-0 hover:underline" @click="editor.revertFile(editor.activeFilePath)">{{ t("ws.reload") }}</button>
    </div>
    <ChangeBar v-if="showsCode && (marks.length || undoProblem)" :key="editor.activeFilePath" :marks="marks" :current="openMark" :problem="undoProblem" @pick="goTo" @problem="undoProblem = $event" />
    <OldLines v-if="oldLines" :style="textZoom('fileText')" :text="oldLines" @close="oldLines = ''" />
    <div class="flex-1 min-h-0">
      <CommitDiff v-if="currentDiff?.creature" :key="currentDiff.id" :file="currentDiff" :text-size="textSize('fileText')" :language="languageOf(currentDiff.path)" @ask="askDiff">
        <template #mark="{ mark: part }"><AskAboutButton :keys="ASK_KEYS" @ask="askDiff(part)" @say="sayDiff(part, $event)" /></template>
      </CommitDiff>
      <DiffView v-else-if="currentDiff" :text-size="textSize('fileText')" :original="currentDiff.old" :modified="currentDiff.new" :language="languageOf(currentDiff.path)" @ask="askDiff">
        <template #mark="{ mark: part }"><AskAboutButton :keys="ASK_KEYS" @ask="askDiff(part)" @say="sayDiff(part, $event)" /></template>
      </DiffView>
      <FileSide v-else-if="currentFile" :key="currentFile.id" :payload="currentFile.file" />
      <template v-else-if="editor.activeFile">
        <FileViewHost v-if="activeView" :key="activeView.key" :style="textZoom('fileText')" :view="activeView" :path="editor.activeFilePath" :content="editor.activeFile.content" :language="editor.activeFile.language || languageOf(editor.activeFilePath)" />
        <VditorEditor v-else-if="isMarkdown && richMarkdown" ref="richEl" :text-size="textSize('fileText')" :buffer="editor.activeFile" :file-path="editor.activeFilePath" :content="editor.activeFile.content" @edit="onEdit" @change="onChange" @save="onSave" />
        <MonacoEditor v-else ref="codeEl" :text-size="textSize('fileText')" :buffer="editor.activeFile" :file-path="editor.activeFilePath" :content="editor.activeFile.content" :language="editor.activeFile.language || languageOf(editor.activeFilePath)" :place="place" :changes="marks" :change="openMark" @edit="onEdit" @change="onChange" @save="onSave" @mark="mark = $event" @ask="ask" @pick="openMark = openMark === $event ? '' : $event">
          <template #mark><AskAboutButton :keys="ASK_KEYS" @ask="ask" @say="say" /></template>
          <template #change><ChangeStrip v-if="shownMark" :key="openMark" :mark="shownMark" @close="openMark = ''" @problem="undoProblem = $event" /></template>
        </MonacoEditor>
      </template>
      <div v-else class="h-full flex flex-col items-center justify-center gap-2 px-6 text-center text-warm-400 kt-text-body">
        <span class="i-carbon-document text-3xl opacity-30" />
        <span>{{ editor.loading ? t("loading") : t("ws.pickFile") }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { ElMessageBox } from "element-plus"
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from "vue"

import PathText from "@/design/PathText.vue"
import { useChosenInView } from "@/design/choice/useChosenInView"
import { wheelAlong } from "@/design/dom/wheelAlong"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { findPlace } from "@/features/files/reference/fileReference"
import MonacoEditor from "@/features/editor/MonacoEditor.vue"
import { VditorEditor } from "@/features/editor/lazyVditor"
import { useCommitChanges } from "@/features/session/model/changes/commitChanges"
import { useFileMarks } from "@/features/session/model/changes/fileMarks"
import { useSettled } from "@/features/session/model/changes/useSettled"
import { fileKind } from "@/features/files/fileKind"
import { THIS_SERVER, filesAt } from "@/features/files/filesAt"
import { creaturePlace } from "@/features/files/reference/creaturePlace"
import { useAskAbout } from "@/features/files/reference/useAskAbout"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { baseName, languageOf } from "@/features/files/languageOf"
import { useV2T } from "@/platform/i18n/sessionTexts"
import AskAboutButton from "@/features/session/side/file/AskAboutButton.vue"
import OldLines from "@/features/session/side/file/OldLines.vue"
import FileSide from "@/features/session/side/FileSide.vue"
import ChangeBar from "@/features/session/workspace/ChangeBar.vue"
import ChangeStrip from "@/features/session/workspace/ChangeStrip.vue"
import CommitDiff from "@/features/session/workspace/CommitDiff.vue"
import DiffView from "@/features/session/workspace/DiffView.vue"
import { fileKey, fullPath, pathBelow, pathKey } from "@/features/files/paths"
import { workFolders } from "@/features/files/workFolders"
import FileViewHost from "@/ext/kinds/panels/FileViewHost.vue"
import { defaultFileView, fileViewsFor } from "@/ext/kinds/panels/fileViews"
import { useEditorStore } from "@/features/editor/editor"
import { useI18n } from "@/platform/i18n/i18n"
import { displayAccelerator } from "@/platform/desktop/accelerator"
import { readWorkspaceText } from "@/platform/api/workspaceFiles"
import { textSize, textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"

/**
 * The workspace editor: open-file tabs of the session's editor store,
 * Monaco (or the rich markdown editor), read-only diff tabs for an agent
 * edit's before / after or for a file and the last commit, and tabs of pictures and other files it cannot edit. Marked lines can go into the draft; `ask` is
 * emitted before they do; `change-shown` brings the `fileKey` of the file that is compared
 * with the last commit, or "". Lines that creatures changed carry a mark with its undo.
 */
const emit = defineEmits(["ask", "change-shown"])

const t = useV2T()
const { t: it } = useI18n()
const ctx = useSessionV2()
const editor = useEditorStore()
const about = useAskAbout(ctx)
const ASK_KEYS = displayAccelerator("CommandOrControl+I")
const extras = ref([])
const activeExtra = ref(null)
const richFiles = ref(new Set())
let diffSeq = 0
const tabsEl = ref(null)
useChosenInView(tabsEl, () => activeExtra.value || editor.activeFilePath)
// The kinds of files that are opened as text.
const EDITED = ["text", "markdown", "html"]

const current = computed(() => extras.value.find((d) => d.id === activeExtra.value) || null)
const currentDiff = computed(() => (current.value?.file ? null : current.value))
const currentFile = computed(() => (current.value?.file ? current.value : null))
const isMarkdown = computed(() => /\.(md|markdown|mdx)$/i.test(editor.activeFilePath || ""))
const richMarkdown = computed(() => richFiles.value.has(editor.activeFilePath))

function selectFile(path) {
  activeExtra.value = null
  wanted = path
  editor.selectFile(path)
}

async function closeFile(path) {
  if (editor.openFiles[path]?.dirty) {
    try {
      await ElMessageBox.confirm(t("ws.closeDirty", { name: baseName(path) }), t("ws.closeDirtyTitle"), {
        type: "warning",
        confirmButtonText: t("ws.discard"),
        cancelButtonText: t("ws.keep"),
      })
    } catch {
      return
    }
  }
  editor.closeFile(path)
}

// The source of a picture that is shown was opened.
watch(
  () => editor.activeFilePath,
  (path) => path && path === currentFile.value?.path && (activeExtra.value = null),
)

const isElsewhere = (node) => !!node && node !== THIS_SERVER

/** Ask about the changed file at `path` of another machine than `node`; false when the user keeps it. */
async function giveWay(path, node) {
  const inTheWay = () => editor.openFiles[path]?.dirty && editor.openFiles[path].node !== node
  if (inTheWay()) await closeFile(path)
  return !inTheWay()
}

const inFolder = (path) => fullPath(ctx.instance.value?.pwd || "", path)
/** The open tab of the file at `path`, whatever way it is spelled, or `path` for a new one. */
const tabOf = (path) => editor.openFilePaths.find((open) => pathKey(fullPath("", open)) === pathKey(fullPath("", path))) || path

// The file the user asked for last.
let wanted = ""

/** Open a file of the workspace; one that the editor cannot show gets a view of its own, which also says why. */
async function openFile(path, node = editor.node) {
  activeExtra.value = null
  const whole = inFolder(path)
  const at = tabOf(whole === fullPath("", path) ? path : whole)
  wanted = at
  if (!(await giveWay(at, node))) return
  if (EDITED.includes(fileKind(at)) || defaultFileView(at)) {
    await editor.openFile(at, node)
    if (editor.openFiles[at] || wanted !== at) return
  }
  showFile(at, node)
}

function showFile(path, node) {
  const id = `file:${node}:${pathKey(fullPath("", path))}`
  const scope = { session: ctx.instanceId.value, creature: "" }
  if (!extras.value.some((one) => one.id === id)) extras.value = [...extras.value, { id, path, node, file: { path, machine: node, scope } }]
  activeExtra.value = id
}

function showDiff({ path, node, old, new: next }) {
  wanted = ""
  const existing = extras.value.find((d) => d.path === path && d.node === node && d.old === old && d.new === next)
  if (existing) {
    activeExtra.value = existing.id
    return
  }
  const id = `diff:${++diffSeq}`
  extras.value = [...extras.value, { id, path, node, old, new: next }]
  activeExtra.value = id
}

/** Compare the file at `path` with the last commit, read through `creature`. */
function showChange({ path, node, creature }) {
  wanted = ""
  const id = `commit:${fileKey(node, path)}`
  if (!extras.value.some((one) => one.id === id)) extras.value = [...extras.value, { id, path, node, creature }]
  activeExtra.value = id
}

// The shown file, itself or its difference, with a creature that works in the folder it lies in.
const fileShown = computed(() => {
  const file = currentDiff.value || (!activeExtra.value && editor.activeFile && { path: editor.activeFilePath, node: editor.activeFile.node })
  if (!file) return null
  const path = fullPath("", file.path)
  const below = workFolders(ctx.instance.value).filter((one) => fileKey(one.node, "") === fileKey(file.node, "") && pathBelow(one.pwd, path) !== path)
  const folder = below.sort((a, b) => b.pwd.length - a.pwd.length)[0]
  return { path: file.path, node: file.node || THIS_SERVER, creature: file.creature || folder?.creature || "" }
})
const committed = useCommitChanges(ctx, () => workFolders(ctx.instance.value).find((one) => one.creature === fileShown.value?.creature))
const openRow = computed(() => fileShown.value && committed.rowAt(fileShown.value.path, fileShown.value.node))
// As the list of changes names it: below the folder of the repository.
const shownPath = computed(() => (currentDiff.value.creature ? pathBelow(committed.state.value.repo || "", currentDiff.value.path) : currentDiff.value.path))
watch(
  () => (currentDiff.value?.creature ? fileKey(currentDiff.value.node, currentDiff.value.path) : ""),
  (key) => emit("change-shown", key),
)

// The lines the user marked in the open file: `{from, to, quote}`.
const mark = shallowRef(null)
const opened = computed(() => {
  const file = editor.activeFile
  if (activeExtra.value || !file) return null
  const { from, to, quote } = mark.value || {}
  return { path: editor.activeFilePath, machine: file.node, unsaved: file.dirty, ...(from ? { lines: [from, to], quote } : {}) }
})
const owner = {}
watch(opened, (file) => ctx.viewing.show(owner, file), { immediate: true })
onBeforeUnmount(() => ctx.viewing.show(owner, null))

function marked() {
  const { quote, ...file } = opened.value
  return { ...file, ...quote() }
}
function ask() {
  emit("ask")
  void about.ask(marked())
}
function say(text) {
  emit("ask")
  void about.say(marked(), text)
}

/** Lines of the shown change: old ones as removed, new ones where the file has them now. */
async function markedInDiff({ side, quote, from, to }) {
  const { path, node, creature } = currentDiff.value
  const { text, cut } = quote()
  // Beside the last commit stand whole files, so their numbers are those of the lines.
  const file = { path, machine: node, text, cut, ...(creature ? { lines: [from, to] } : {}) }
  if (side === "old") return { ...file, diff: true, text: text.replace(/^/gm, "-") }
  try {
    const { content } = await filesAt(node).readFile(path)
    const found = findPlace(content, file)
    return found ? { ...file, lines: [found.from, found.to] } : file
  } catch {
    return file
  }
}
async function askDiff(part) {
  const file = await markedInDiff(part)
  emit("ask")
  void about.ask(file)
}
async function sayDiff(part, text) {
  const file = await markedInDiff(part)
  emit("ask")
  void about.say(file, text)
}

// Where a link or a reference leads in the open file, and what it said there when that is gone.
const place = shallowRef(null)
// The id of the changed place whose strip is open.
const openMark = ref("")
const undoProblem = ref("")
const oldLines = ref("")
watch(
  () => editor.activeFilePath,
  () => {
    mark.value = place.value = null
    oldLines.value = openMark.value = undoProblem.value = ""
  },
  { flush: "sync" },
)

/** Open a text file that a conversation names, at its lines; false for what the editor cannot show. */
async function openNamed({ path, line, endLine, place: said, machine, scope }) {
  if (!EDITED.includes(fileKind(path))) return false
  const node = machine || creaturePlace(ctx, scope.creature).node
  try {
    if (!machine) path = (await readWorkspaceText(scope, path)).path
  } catch {
    return false
  }
  path = tabOf(path)
  if (!(await giveWay(path, node))) return true
  const wasOpen = !!editor.openFiles[path]
  await editor.openFile(path, node)
  if (editor.activeFilePath !== path) return false
  if (wasOpen) await editor.syncFromDisk(path)
  activeExtra.value = null
  if (!line && !said) return true
  showCode(path)
  const lines = said?.lines || (line ? [line, endLine || line] : null)
  place.value = findPlace(editor.activeFile.content, { ...said, lines })
  oldLines.value = place.value ? "" : said?.text || ""
  return true
}

function closeExtra(id) {
  extras.value = extras.value.filter((d) => d.id !== id)
  if (activeExtra.value === id) activeExtra.value = extras.value.at(-1)?.id || null
}

const viewChoice = ref({})
const availableViews = computed(() => fileViewsFor(editor.activeFilePath))
const activeView = computed(() => {
  const path = editor.activeFilePath
  const chosen = viewChoice.value[path]
  if (chosen === "code") return null
  if (chosen) return availableViews.value.find((view) => view.key === chosen) || null
  return defaultFileView(path)
})

// Picking the shown view again returns to the code editor.
function toggleView(view) {
  const path = editor.activeFilePath
  viewChoice.value = { ...viewChoice.value, [path]: activeView.value?.key === view.key ? "code" : view.key }
}

/** Show the text of a file, not its rendered page. */
function showCode(path) {
  viewChoice.value = { ...viewChoice.value, [path]: "code" }
  richFiles.value = new Set([...richFiles.value].filter((one) => one !== path))
}

function toggleRich() {
  const next = new Set(richFiles.value)
  if (next.has(editor.activeFilePath)) next.delete(editor.activeFilePath)
  else next.add(editor.activeFilePath)
  richFiles.value = next
}

const codeEl = ref(null)
const fileMarks = useFileMarks(ctx)
const showsCode = computed(() => !activeExtra.value && editor.activeFile && !activeView.value && !(isMarkdown.value && richMarkdown.value))
const marks = computed(() => {
  const file = editor.activeFile
  return showsCode.value ? fileMarks.marksIn({ path: editor.activeFilePath, node: file.node, text: file.content, saved: file.diskContent }) : []
})
const shownMark = computed(() => marks.value.find((one) => one.id === openMark.value) || null)
void fileMarks.refresh()
useSettled(ctx.chat, fileMarks.refresh)
// What git compares is the file on disk.
watch(
  () => [editor.activeFilePath, editor.activeFile?.diskContent],
  ([path, saved], [before, was]) => path === before && saved !== was && void fileMarks.refresh(),
)

async function goTo(id) {
  openMark.value = id
  await nextTick()
  codeEl.value?.reveal(id)
}

function onChange(content, buffer, path) {
  editor.updateContent(path, content, buffer)
}

function onEdit(buffer, path) {
  editor.markEdited(path, buffer)
}

// A reload keeps what was typed up to the last key.
const richEl = ref(null)
const flush = () => (codeEl.value || richEl.value)?.flush?.()
window.addEventListener("pagehide", flush)
onBeforeUnmount(() => window.removeEventListener("pagehide", flush))

// A file kept over a reload may have changed on disk meanwhile.
for (const path of editor.openFilePaths) if (editor.openFiles[path].dirty) void editor.syncFromDisk(path)

function onSave(buffer, path) {
  if (editor.openFiles[path] === buffer) editor.saveFile(path)
}

defineExpose({ openFile, openNamed, showDiff, showChange })
</script>
