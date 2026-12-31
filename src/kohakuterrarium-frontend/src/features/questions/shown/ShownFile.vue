<template>
  <div class="h-full flex flex-col min-h-0" :data-test="`shown-file-${kind}`">
    <div class="shrink-0 min-h-9 flex items-center gap-2 px-3 border-b kt-v2-line kt-text-caption text-warm-500">
      <span class="min-w-0 truncate font-mono" :title="signsShown(item.path || item.name)">{{ signsShown(item.name) }}</span>
      <span v-if="number > 1" class="shrink-0" data-test="shown-number">{{ t("pearl.version", { n: number }) }}</span>
      <span class="flex-1" />
      <LeaveOut v-if="version && !item.option && !(files?.length > 1)" :version="version" :place="item.name" />
      <button v-if="former && comparable" type="button" class="kt-shown-button" :class="since ? 'text-iolite dark:text-iolite-light' : ''" :aria-pressed="since" data-test="shown-since" @click="since = !since">{{ t(kind === "image" ? "question.before" : "question.sinceLast") }}</button>
      <a v-if="item.url" class="kt-shown-button" :href="item.url" :download="fileName" :title="t('question.download')" :aria-label="t('question.download')"><span class="i-carbon-download" /></a>
    </div>
    <div class="flex-1 min-h-0">
      <p v-if="error" class="m-0 p-6 text-center kt-text-body text-warm-500" role="alert" data-test="shown-error">{{ error }}</p>
      <ShownPicture v-else-if="kind === 'image'" :src="since ? former.url : item.url" :name="item.name" :marks="since ? [] : marks" :markable="!closed && !since" @pick="pickArea" />
      <iframe v-else-if="kind === 'pdf'" :src="`${item.url}#view=FitH`" :title="item.name" class="w-full h-full border-0" />
      <video v-else-if="kind === 'video'" :src="item.url" controls class="max-w-full max-h-full m-auto block" />
      <audio v-else-if="kind === 'audio'" :src="item.url" controls class="m-6" />
      <p v-else-if="kind === 'binary'" class="m-0 p-6 text-center kt-text-body text-warm-500">{{ t("question.noPreview") }}</p>
      <PageOfFile v-else-if="kind === 'html' && page && !files" :key="page.id" :html="page.html" :arriving="page.arriving" :title="fileName" :folder="folder" @open-file="$emit('openFile', { ...$event, folder })" @folder-gone="load">
        <template #waiting
          ><p class="m-0 p-6 text-center kt-text-body text-warm-500 tabular-nums" data-test="shown-loading">{{ loadingText }}</p></template
        >
      </PageOfFile>
      <p v-else-if="text == null" class="m-0 p-6 text-center kt-text-body text-warm-500 tabular-nums" data-test="shown-loading">{{ loadingText }}</p>
      <div v-else-if="files" class="h-full overflow-auto" data-test="shown-diff">
        <p v-if="!files.length" class="m-0 p-6 text-center kt-text-body text-warm-500">{{ t("question.nothingNew") }}</p>
        <section v-for="(file, f) in files" :key="file.path">
          <h5 v-if="files.length > 1 || file.path" class="m-0 pl-3 pr-1.5 py-1 min-h-9 flex items-center gap-2 kt-text-caption font-medium text-warm-700 dark:text-warm-200">
            <span class="min-w-0 break-all font-mono">{{ signsShown(file.path) }}</span>
            <span v-if="file.notes?.length" class="shrink-0 font-normal text-warm-500" data-test="shown-notes">{{ file.notes.map((note) => t(`question.file.${note}`)).join(" · ") }}</span>
            <span class="flex-1" />
            <LeaveOut v-if="version && files.length > 1" :version="version" :place="nameOf(file)" />
          </h5>
          <UnifiedDiff :hunks="file.hunks" :askable="!closed" :picked="picked?.file === f ? picked : null" @pick="pickLines(f, $event)" />
        </section>
      </div>
      <ShownText v-else-if="kind === 'markdown'" :text="text" :markable="!closed" :picked="!!picking" @pick="pickWords" />
      <CodeFileView v-else class="h-full" :text="text" :language="languageOf(item.name)" wrap :asks="closed ? '' : 'tap'" :chosen="picked?.lines || null" @tap="pickCode" />
    </div>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, onBeforeUnmount, ref, shallowRef, watch } from "vue"

import UnifiedDiff from "@/design/diff/UnifiedDiff.vue"
import { partOf } from "@/design/diff/diffLines"
import PageOfFile from "@/features/pageFrame/PageOfFile.vue"
import { beginPage } from "@/features/pageFrame/page/arrivingPage"
import { rootOf } from "@/features/pageFrame/page/namedFiles"
import { fullPath } from "@/features/files/paths"
import { useLoadingText } from "@/features/files/useLoadingText"
import { shownKind } from "@/features/questions/model"
import { newInPatch, patchFiles, textHunks } from "@/features/questions/shown/compare"
import LeaveOut from "@/features/questions/shown/LeaveOut.vue"
import ShownPicture from "@/features/questions/shown/ShownPicture.vue"
import ShownText from "@/features/questions/shown/ShownText.vue"
import { baseName, languageOf } from "@/features/files/languageOf"
import CodeFileView from "@/features/files/CodeFileView.vue"
import api from "@/platform/api/api"
import { openPageFolder, readArtifactParts } from "@/platform/api/workspaceFiles"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * A file as it was when the question was asked. `former` is the one the version before
 * had: what is new since then can be shown alone. While the question is not `closed`, a
 * line, a changed part or an area of a picture emits `pick` with `{place, at}`; `marks`
 * are the areas that have a remark. `number` is that of the version; with its id `version`
 * a part can be left out of a yes. `scope` names the creature that asks, and its folder `pwd`: a page loads what
 * lies beside it now, and `openFile` is emitted with `{path, hash, folder}` when it leads to
 * another file there.
 */
const props = defineProps({
  item: { type: Object, required: true },
  former: { type: Object, default: null },
  marks: { type: Array, default: () => [] },
  number: { type: Number, default: 1 },
  version: { type: String, default: "" },
  closed: { type: Boolean, default: false },
  picking: { type: Object, default: null },
  scope: { type: Object, default: null },
})
const emit = defineEmits(["pick", "openFile"])

const TEXTS = ["diff", "markdown", "html", "text"]
// A text of more is only offered to download, and a page of more shows while it loads.
const MOST = 2_000_000

const { t } = useI18n()
const isLong = computed(() => ["diff", "markdown", "text"].includes(shownKind(props.item)) && props.item.size > MOST)
const kind = computed(() => (isLong.value ? "binary" : shownKind(props.item)))
const fileName = computed(() => baseName(props.item.name))
const comparable = computed(() => ["image", ...TEXTS].includes(kind.value))
const since = ref(false)
const text = ref(null)
const before = ref(null)
// What a page is shown from: `{id, html}`, or `{id, arriving}` while its text comes.
const page = shallowRef(null)
const { progress, loadingText } = useLoadingText()
const folder = shallowRef(null)
const failed = ref(false)
const error = computed(() => (props.item.url ? failed.value && t("question.fileGone") : t("question.notCopied", { path: props.item.path || props.item.name })))
const picked = computed(() => props.picking?.view || null)

let isGone = false
let request = null
let pages = 0
const read = async (url) => (await api.get(url.replace(/^\/api/, ""), { responseType: "text" })).data

async function load() {
  request?.abort()
  const mine = (request = new AbortController())
  text.value = before.value = page.value = progress.value = null
  failed.value = since.value = false
  const { url } = props.item
  if (!url || !TEXTS.includes(kind.value)) return
  try {
    const { path } = props.item
    const beside = kind.value === "html" && props.scope && path ? openPageFolder(props.scope, path) : null
    const isLarge = kind.value === "html" && props.item.size > MOST
    const onProgress = (now) => mine === request && (progress.value = now)
    const options = { signal: mine.signal, onProgress }
    const begun = isLarge ? beginPage((onText) => readArtifactParts(url, { ...options, onText })) : read(url)
    const [found, its] = await Promise.all([begun, beside])
    if (mine !== request || isGone) return its?.close()
    folder.value?.close()
    folder.value = its && { ...its, root: rootOf(fullPath(props.scope.pwd || "", path), its.own) }
    page.value = { id: ++pages, ...(isLarge ? { arriving: found.arriving } : { html: found }) }
    const whole = isLarge ? await found.whole : found
    if (mine === request) text.value = whole
  } catch {
    if (mine === request) failed.value = true
  }
}
watch(() => props.item.url, load, { immediate: true })
onBeforeUnmount(() => {
  isGone = true
  request?.abort()
  folder.value?.close()
})
watch(since, async (on) => {
  if (!on || before.value != null || !TEXTS.includes(kind.value)) return
  try {
    before.value = await read(props.former.url)
  } catch {
    since.value = false
  }
})

const files = computed(() => {
  const compare = since.value && before.value != null && text.value != null
  if (kind.value === "diff") {
    const all = patchFiles(text.value)
    return compare ? newInPatch(all, before.value) : all
  }
  return compare ? [{ path: "", hunks: textHunks(before.value, text.value) }] : null
})

/** `name:12` or `name:12-15`, and of a single line its text: the same for the user and the creature. */
function lineWords(name, [from, to], row) {
  const words = row.trim().slice(0, 120)
  return `${name}:${from === to ? from : `${from}-${to}`}${from === to && words ? ` \`${words}\`` : ""}`
}

/** A file of a patch as the creature reads it. */
const nameOf = (file) => [props.item.name, file.path].filter((one, i, all) => one && all.indexOf(one) === i).join(" ")

function pickLines(f, { hunk, from, to }) {
  const file = files.value[f]
  const { lines, rows } = partOf(file.hunks[hunk], from, to)
  const name = nameOf(file)
  emit("pick", { place: lines ? lineWords(name, lines, rows[0]) : name, view: { file: f, hunk, from, to } })
}

function pickCode(line) {
  const row = text.value.split("\n")[line - 1] || ""
  emit("pick", { place: lineWords(props.item.name, [line, line], row), view: { lines: { from: line, to: line } } })
}

function pickWords({ line, words }) {
  const place = line ? lineWords(props.item.name, [line, line], words) : `${props.item.name} \`${words.slice(0, 120)}\``
  emit("pick", { place })
}

function pickArea(at) {
  emit("pick", { place: `${props.item.name} x ${at.x}-${at.x + at.w}% y ${at.y}-${at.y + at.h}%`, at })
}
</script>

<style scoped>
.kt-shown-button {
  display: inline-flex;
  flex: none;
  align-items: center;
  min-height: 1.75rem;
  padding: 0 0.5rem;
  border: 0;
  border-radius: 0.375rem;
  background: transparent;
  color: inherit;
  font-size: var(--kt-fs-caption);
  text-decoration: none;
  cursor: pointer;
}
.kt-shown-button:hover {
  background: rgb(120 110 98 / 0.14);
}
</style>
