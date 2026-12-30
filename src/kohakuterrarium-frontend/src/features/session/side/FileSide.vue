<template>
  <div v-text-place="isText && 'fileText'" class="h-full flex flex-col min-h-0" data-test="v2-side-file">
    <div v-if="!bare" class="shrink-0 flex items-center gap-1 px-2 h-9 border-b kt-v2-line kt-text-caption text-warm-500">
      <button v-if="payload.back" class="kt-file-btn" :title="t('side.file.back')" data-test="file-back" @click="ctx.openSide(payload.back.kind, payload.back.payload)"><span class="i-carbon-chevron-left" /></button>
      <span class="min-w-0 truncate font-mono px-1" dir="rtl" :title="signsShown(isArtifact ? label : fullPath)"
        ><bdi>{{ signsShown(label) }}</bdi></span
      >
      <span v-if="lineLabel" class="shrink-0 rounded-full px-1.5 bg-amber/15 text-amber-shadow dark:text-amber-light font-mono kt-text-micro" data-test="file-line">{{ lineLabel }}</span>
      <span class="flex-1" />
      <TextSizeButton v-if="isText" place="fileText" class="w-7 h-6 rounded kt-text-body hover:bg-warm-500/14" />
      <button v-if="canToggle" class="kt-file-btn" :class="{ 'text-iolite': source }" :title="source ? t('side.file.preview') : t('side.file.source')" data-test="file-source" @click="toggleSource"><span :class="source ? 'i-carbon-view' : 'i-carbon-code'" /></button>
      <button class="kt-file-btn" :title="t('side.file.copyPath')" data-test="file-copy" @click="copyPath"><span :class="copied ? 'i-carbon-checkmark text-sage' : 'i-carbon-copy'" /></button>
      <button v-if="canDownload" class="kt-file-btn" :title="t('side.canvas.download')" data-test="file-download" @click="download"><span class="i-carbon-download" /></button>
      <button v-if="text && machine && !isCompact" class="kt-file-btn" :title="t('side.file.workspace')" data-test="file-workspace" @click="openInWorkspace"><span class="i-carbon-edit" /></button>
      <button class="kt-file-btn" :title="t('side.file.reload')" data-test="file-reload" @click="load"><span class="i-carbon-renew" :class="{ 'animate-spin': loading }" /></button>
    </div>
    <p v-if="isElsewhere && !error" class="shrink-0 px-3 py-1 border-b kt-v2-line kt-text-caption text-warm-500" data-test="file-elsewhere">{{ t("side.file.elsewhere") }}</p>
    <div class="flex-1 min-h-0">
      <div v-if="error" class="h-full flex flex-col items-center justify-center gap-2 px-6 text-center" role="alert" data-test="file-error">
        <span class="i-carbon-document-unknown text-2xl text-warm-400" />
        <span class="kt-text-caption text-warm-600 dark:text-warm-300">{{ fileErrorText(error, tGlobal) }}</span>
        <span class="kt-text-caption text-warm-400 font-mono break-all">{{ signsShown(readablePath(payload.path)) }}</span>
      </div>
      <div v-else-if="loading && !text && !url" class="h-full flex items-center justify-center kt-text-caption text-warm-400 tabular-nums" data-test="file-loading">{{ loadingText }}</div>
      <div v-else-if="view === 'code' && text" class="h-full flex flex-col">
        <OldLines v-if="oldLines" :style="textZoom('fileText')" :text="oldLines" @close="oldLines = ''" />
        <CodeFileView class="flex-1 min-h-0" :style="textZoom('fileText')" :text="text.content" :language="text.language" :line="place?.from ?? null" :end-line="place?.to ?? null" :wrap="wrap" :asks="ctx.phone.value ? 'tap' : 'mark'" :chosen="chosen" @mark="mark = $event" @tap="$emit('tap', $event)">
          <template #mark><AskAboutButton @ask="about.ask(fileAt(mark))" @say="about.say(fileAt(mark), $event)" /></template>
        </CodeFileView>
      </div>
      <div v-else-if="view === 'markdown' && text" class="md-document h-full overflow-auto px-5 py-4 kt-text-emphasis text-warm-800 dark:text-warm-200" :style="textZoom('fileText')" data-test="file-markdown"><MarkdownRenderer :content="text.content" /></div>
      <div v-else-if="view === 'html' && text" class="h-full relative">
        <div v-if="text.arriving && !isSeen" class="absolute inset-0 flex items-center justify-center kt-text-caption text-warm-400 tabular-nums" data-test="file-loading">{{ loadingText }}</div>
        <AppFrame :key="`${text.modified} ${folder?.base}`" :class="{ 'opacity-0 pointer-events-none': text.arriving && !isSeen }" :html="text.arriving ? null : text.content" :arriving="text.arriving" :title="name" :folder="folder" bridge fill @shown="isSeen = true" @open-file="openBeside" @folder-gone="load()" />
      </div>
      <template v-else-if="url || kind === 'binary'">
        <p v-if="unplayable" class="px-3 py-1 border-b kt-v2-line kt-text-caption text-warm-500" role="alert" data-test="file-unplayable">{{ tGlobal("app.fileUnplayable", { name }) }}</p>
        <PictureView v-if="kind === 'image'" :key="payload.path" :src="url" :name="name" :drawing="/\.svg$/i.test(name)" data-test="file-image" />
        <iframe v-else-if="kind === 'pdf' && canShowPdf" :src="pdfUrl" :title="name" class="w-full h-full border-0" data-test="file-pdf" />
        <div v-else-if="kind === 'video'" class="h-full flex items-center justify-center p-4 bg-warm-100 dark:bg-warm-950"><video :src="url" controls class="max-w-full max-h-full rounded" @error="onUnplayable" /></div>
        <div v-else-if="kind === 'audio'" class="h-full flex items-center justify-center p-4"><audio :src="url" controls @error="onUnplayable" /></div>
        <div v-else class="h-full flex flex-col items-center justify-center gap-3 kt-text-caption text-warm-500">
          <span>{{ t("side.file.noPreview") }}</span>
          <button class="h-7 px-3 rounded-md bg-iolite text-white" @click="download">{{ t("side.canvas.download") }}</button>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { formatBytes } from "@/design/format/bytes"
import { signsShown } from "@/design/format/signs"
import { computed, onActivated, onBeforeUnmount, onDeactivated, ref, shallowRef, watch } from "vue"

import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import { findPlace, quoteText } from "@/features/files/reference/fileReference"
import AppFrame from "@/features/pageFrame/AppFrame.vue"
import { arrivingPage } from "@/features/pageFrame/page/arrivingPage"
import { rootOf } from "@/features/pageFrame/page/namedFiles"
import { readablePath } from "@/features/files/uiFiles"
import { useSettled } from "@/features/session/model/changes/useSettled"
import { fileKind, hasSource } from "@/features/files/fileKind"
import { creaturePlace } from "@/features/files/reference/creaturePlace"
import { useAskAbout } from "@/features/files/reference/useAskAbout"
import { provideFileMedia, readBeside } from "@/features/files/workspaceMedia"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { baseName } from "@/features/files/languageOf"
import AskAboutButton from "@/features/session/side/file/AskAboutButton.vue"
import CodeFileView from "@/features/files/CodeFileView.vue"
import PictureView from "@/features/pictures/PictureView.vue"
import OldLines from "@/features/session/side/file/OldLines.vue"
import { fullPath as wholePath, pathBelow } from "@/features/files/paths"
import { useDensity } from "@/platform/device/useDensity"
import { useCopy } from "@/platform/clipboard/useCopy"
import { provideFileLinks } from "@/features/markdown/fileLinks"
import { useEditorStore } from "@/features/editor/editor"
import { THIS_SERVER } from "@/features/files/filesAt"
import { useI18n } from "@/platform/i18n/i18n"
import { downloadWorkspaceFile, fileErrorText, fileTag, imageUrl, openMedia, openPageFolder, readWorkspaceParts, readWorkspaceShown, readWorkspaceText } from "@/platform/api/workspaceFiles"
import { textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"

/**
 * One file named in the conversation, read-only beside the chat. `payload`:
 * {path, line, endLine, place, machine, scope: {session, creature}, from, back}.
 * With `machine` the file is any one there, by its whole path. `folder` is that of the page
 * whose link led here: this one too may load what lies there; `hash` is the place in it.
 * `from` is the file whose text named it, so the path is tried beside that file
 * first; `back` is the side view ({kind, payload}) to return to. `place` is what a
 * reference says of its lines, which are looked for when the file changed. `bare`
 * leaves out the toolbar for a page that has its own and drives the exposed actions;
 * `wrap` breaks long lines of a text. Marked lines can go into the draft; on a phone
 * a tapped line emits `tap`, and `chosen` colours the lines taken.
 */
const props = defineProps({
  payload: { type: Object, required: true },
  bare: { type: Boolean, default: false },
  wrap: { type: Boolean, default: false },
  chosen: { type: Object, default: null },
})
defineEmits(["tap"])

const ctx = useSessionV2()
const t = useV2T()
const { t: tGlobal } = useI18n()
const editor = useEditorStore()
const { isCompact } = useDensity()

const text = shallowRef(null)
const url = ref("")
const error = ref(null)
const loading = ref(false)
// How far the reading at work is, `{loaded, size}` in bytes, once that is known.
const progress = shallowRef(null)
const loadingText = computed(() => {
  const { loaded, size } = progress.value || {}
  const said = tGlobal("chat.file.loading")
  return size ? `${said} ${formatBytes(loaded)} / ${formatBytes(size)}` : said
})
// Whether anything of a page that still arrives can be seen.
const isSeen = ref(false)
const source = ref(false)
const { copied, copy } = useCopy()
const foundPath = ref("")
// What a page may load from its folder, and from where a player loads a film or a sound.
const folder = shallowRef(null)
const media = shallowRef(null)
const unplayable = ref(false)

const kind = computed(() => fileKind(props.payload.path))
const name = computed(() => baseName(props.payload.path))
const canToggle = computed(() => (source.value || !error.value) && hasSource(props.payload.path))
const wantsText = computed(() => source.value || ["text", "markdown", "html"].includes(kind.value))
const view = computed(() => (!source.value && ["markdown", "html"].includes(kind.value) ? kind.value : "code"))
const shownPath = computed(() => foundPath.value || props.payload.path)
const label = computed(() => readablePath(shownPath.value))
const isArtifact = computed(() => label.value !== shownPath.value)
const fullPath = computed(() => text.value?.path || shownPath.value)
// The lines to show, once the file is read: where the reference's lines are now.
const place = computed(() => {
  const { line, endLine, place: said } = props.payload
  if ((!line && !said) || !text.value) return null
  return findPlace(text.value.content, { ...said, lines: said?.lines || (line ? [line, endLine || line] : null) })
})
const lineLabel = computed(() => {
  const { from, to } = place.value || {}
  return from ? (from === to ? `${from}` : `${from}–${to}`) : ""
})
const oldLines = ref("")
watch([text, () => props.payload], ([now]) => (oldLines.value = now && !place.value ? props.payload.place?.text || "" : ""))
const canShowPdf = globalThis.navigator?.pdfViewerEnabled !== false
const pdfUrl = computed(() => (props.payload.line ? url.value : `${url.value}#view=FitH`))

// A file that is too large or not text to show can still be downloaded.
const canDownload = computed(() => !error.value || ["binary", "too_large"].includes(error.value.code))
// The machine of the workspace, when this file lies on it.
const machine = computed(() => {
  const instance = ctx.instance.value
  const home = instance?.home_node || THIS_SERVER
  if (props.payload.machine) return props.payload.machine
  const creature = instance?.creatures?.find((c) => c.name === props.payload.scope?.creature)
  const own = creature?.files_node || creature?.home_node || home
  return own === home ? home : ""
})

// The page shows bytes only under a type it chose, so a mislabelled file never becomes a page.
const BLOB_TYPES = { pdf: "application/pdf" }

// Where the file lies, and what of it the user marked.
const about = useAskAbout(ctx)
const own = computed(() => creaturePlace(ctx, props.payload.scope?.creature || ""))
/** Whether the file lies outside the folder in which the creature that named it works. */
const isElsewhere = computed(() => {
  const { pwd } = own.value
  if (!pwd || props.payload.machine || isArtifact.value) return false
  const path = shownPath.value
  const whole = wholePath(pwd, path)
  return path.startsWith("~") || pathBelow(pwd, whole) === whole
})
const mark = shallowRef(null)
const fileAt = (lines) => ({
  path: wholePath(own.value.pwd, fullPath.value),
  machine: props.payload.machine || own.value.node,
  ...(lines ? { lines: [lines.from, lines.to], ...quoteText(text.value.content, lines.from, lines.to) } : {}),
})
const owner = {}
const opened = computed(() => {
  if (ctx.phone.value || error.value || (!text.value && (!url.value || isArtifact.value))) return null
  const { text: marked, cut, ...file } = fileAt(mark.value)
  return { ...file, quote: () => ({ text: marked, cut }) }
})
watch(opened, (file) => ctx.viewing.show(owner, file), { immediate: true })
onActivated(() => ctx.viewing.show(owner, opened.value))
onDeactivated(() => ctx.viewing.show(owner, null))
onBeforeUnmount(() => ctx.viewing.show(owner, null))

// The reading at work, when it last got something, and whether the file may have changed meanwhile.
let request = null
let heardAt = 0
let isAskedAgain = false
// After so long without a byte a reading is begun anew when the file is asked for again.
const STALLED_MS = 30_000
// The path and the tag of the file that is shown (see `fileTag`); "" when they are not known.
let shownTag = ""
let readings = 0

function dropUrl() {
  if (url.value.startsWith("blob:")) URL.revokeObjectURL(url.value)
  url.value = ""
}

/** Have `ref` hold `next`, and end the address that it held before. */
function hold(ref, next) {
  const last = ref.value
  ref.value = next || null
  if (last && last.close !== next?.close) last.close()
}

// On whose behalf the file is read.
const whose = computed(() => (props.payload.machine ? { machine: props.payload.machine } : props.payload.scope))
const locate = (read) => readBeside(props.payload.from, props.payload.path, read)

/**
 * The page to show at `path`. One larger than a text that can be read is `forShow` only, and is
 * here from its first part on: `arriving` holds what has come, `whole` resolves to its text.
 */
async function readPage(path, { isShown, ...options }) {
  try {
    return await readWorkspaceText(whose.value, path, options)
  } catch (cause) {
    if (cause.code !== "too_large") throw cause
    const arriving = arrivingPage()
    let tag = ""
    let begin
    const begun = new Promise((done) => (begin = done))
    const onText = (part, its) => {
      tag = its
      arriving.add(part)
      begin()
    }
    const whole = readWorkspaceParts(whose.value, path, { ...options, onText }).then(arriving.end)
    // What is shown stays until all of the new page is here.
    if (!isShown) await Promise.race([begun, whole])
    const content = isShown ? await whole : ""
    return { path: wholePath(own.value.pwd, path), content, modified: `${tag} ${++readings}`, tag, forShow: true, arriving, whole }
  }
}

/** Whether the file that is shown is still the same, for one byte of it. */
async function isAsShown(options) {
  if (!shownTag) return false
  try {
    const { path, value } = await locate((path) => fileTag(whose.value, path, options))
    return `${path} ${value}` === shownTag
  } catch {
    // Reading it says what is wrong.
    return false
  }
}

/**
 * Read the file; with `again` one that did not change is not read and stays as it stands, marks
 * and all. With `playing` so does a film or a sound, at the place where it is.
 */
async function load({ again = false, playing = again } = {}) {
  request?.abort()
  const mine = new AbortController()
  request = mine
  heardAt = Date.now()
  isAskedAgain = false
  if (kind.value === "binary") return void (request = null)
  loading.value = true
  progress.value = null
  const asText = wantsText.value
  const onProgress = (now) => {
    if (request !== mine) return
    heardAt = Date.now()
    progress.value = now
  }
  const options = { signal: mine.signal, type: BLOB_TYPES[kind.value] || "", onProgress }
  try {
    if (again && (await isAsShown(options))) return
    if (request !== mine) return
    const opened = again && folder.value
    const isMedia = !asText && ["video", "audio"].includes(kind.value)
    const read = async (path) => {
      if (asText && kind.value === "html" && !source.value) return readPage(path, { ...options, isShown: again && !!text.value })
      if (asText) return readWorkspaceText(whose.value, path, options)
      const played = isMedia && (await openMedia(whose.value, path, { ...options, before: playing ? media.value : null }))
      return played || readWorkspaceShown(whose.value, path, options)
    }
    const found = await locate(async (path) => {
      const beside = kind.value === "html" && (opened || openPageFolder(whose.value, path, props.payload.folder))
      try {
        const [content, its] = await Promise.all([read(path), beside])
        return { content, its: its || null }
      } catch (cause) {
        if (!opened) void Promise.resolve(beside).then((its) => its?.close?.())
        throw cause
      }
    })
    const { content, its } = found.value
    const played = content.stamp ? content : null
    const shown = asText ? "" : played?.url || (await imageUrl(content.blob))
    if (request !== mine) {
      if (played !== media.value) played?.close()
      if (its !== opened) its?.close()
      return void URL.revokeObjectURL(shown)
    }
    if (shown !== url.value) unplayable.value = false
    dropUrl()
    hold(media, played)
    const same = again && asText && text.value?.content === content.content
    if (!same) {
      isSeen.value = false
      text.value = asText ? content : null
    }
    shownTag = content.tag ? `${found.path} ${content.tag}` : ""
    hold(folder, its && { ...its, hash: props.payload.hash, root: rootOf(content.path, its.own) })
    url.value = shown
    foundPath.value = found.path
    error.value = null
    if (content.arriving && !content.content) {
      const whole = await content.whole
      if (text.value === content) text.value = { ...content, content: whole }
    }
  } catch (cause) {
    if (request !== mine) return
    dropUrl()
    text.value = null
    shownTag = ""
    error.value = cause
  } finally {
    if (request === mine) {
      loading.value = false
      request = null
      if (isAskedAgain) void load({ again: true })
    }
  }
}

/** Show the file as it is now, for one byte when it has not changed; a reading at work comes to its end first. */
function refresh() {
  if (request && Date.now() - heardAt < STALLED_MS) isAskedAgain = true
  else void load({ again: true })
}

watch(
  () => props.payload,
  (next, last) => {
    const wasSource = source.value
    const isSame = (...keys) => !!last && keys.every((key) => JSON.stringify(last[key]) === JSON.stringify(next[key]))
    // A line number means the text itself, not its rendered page.
    source.value = !!(next.line || next.place) && hasSource(next.path)
    mark.value = null
    if (last && (last.path !== next.path || last.from !== next.from)) {
      text.value = null
      shownTag = ""
      foundPath.value = ""
      error.value = null
      loading.value = false
      dropUrl()
    }
    const isSameFile = isSame("path", "from", "machine", "scope")
    if (isSameFile && isSame("folder", "hash") && wasSource === source.value) refresh()
    else void load({ playing: isSameFile })
  },
  { immediate: true },
)
// What creatures or the reader do to the file shows here too.
useSettled(ctx.chat, refresh)
watch(ctx.undo.times, refresh)
onBeforeUnmount(() => {
  request?.abort()
  request = null
  dropUrl()
  hold(folder)
  hold(media)
})

/** A player gave up: the server was started again, or this browser cannot play the file. */
async function onUnplayable() {
  const now = media.value
  const missed = now && (await now.missed().catch(() => []))
  if (media.value !== now) return
  if (now && !missed) return void load()
  unplayable.value = true
}

function toggleSource() {
  source.value = !source.value
  if (text.value?.forShow) text.value = null
  if (wantsText.value ? !text.value : !url.value) void load()
}

provideFileMedia(
  () => props.payload.scope,
  () => shownPath.value,
)
provideFileLinks((target) => ctx.openSide("file", { ...target, scope: props.payload.scope, from: shownPath.value, back: { kind: "file", payload: props.payload } }))

/** Show another file that the page leads to, with the way back to this one. */
function openBeside({ path, hash, elsewhere }) {
  const { scope, machine: node } = props.payload
  const from = folder.value.folder
  const file = elsewhere ? { path } : { path: from + path, folder: from }
  ctx.openSide("file", { ...file, hash, scope, machine: node, back: { kind: "file", payload: props.payload } })
}

const copyPath = () => copy(fullPath.value)

async function download() {
  try {
    const { value } = await locate((path) => downloadWorkspaceFile(whose.value, path))
    const link = document.createElement("a")
    link.href = URL.createObjectURL(value)
    link.download = name.value
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  } catch (cause) {
    error.value = cause
  }
}

// What is shown has letters of a size of its own.
const isText = computed(() => !!text.value && ["code", "markdown"].includes(view.value))

defineExpose({ canToggle, source, toggleSource, copyPath, copied, download, load, fullPath, place, fileAt, isCode: computed(() => view.value === "code" && !!text.value), isText, canDownload })

function openInWorkspace() {
  editor.openFile(text.value.path, machine.value)
  ctx.setTab("workspace")
}
</script>

<style scoped>
.kt-file-btn {
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  height: 1.5rem;
  border-radius: 0.25rem;
}
.kt-file-btn:hover {
  background: rgb(120 110 98 / 0.14);
}
@media (pointer: coarse) {
  .kt-file-btn {
    width: 2.25rem;
    height: 2.25rem;
  }
}
</style>
