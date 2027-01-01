<template>
  <el-dialog v-model="localOpen" :title="title" width="720px" :close-on-click-modal="true">
    <!-- Nav bar -->
    <div v-if="!unlisted" class="flex items-center gap-2 mb-3">
      <KButton size="sm" icon="i-carbon-arrow-up" :disabled="!parent || isBlocked(parent)" :class="isBlocked(parent) ? 'opacity-50 cursor-not-allowed' : ''" @click="browseTo(parent)">
        {{ t("studio.picker.up") }}
      </KButton>
      <KButton size="sm" icon="i-carbon-data-base" @click="browseTo(null)">
        {{ t("studio.picker.roots") }}
      </KButton>
      <input v-if="typing || (!current && !loading)" ref="pathInput" v-model="typed" data-testid="picker-path-input" class="flex-1 min-w-0 rounded border border-warm-300 bg-white px-3 py-1.5 font-mono kt-text-caption text-warm-800 outline-none focus:border-iolite dark:border-warm-700 dark:bg-warm-900 dark:text-warm-100" :placeholder="t('studio.picker.typePath')" :aria-label="t('studio.picker.typePath')" @keydown.enter.prevent="goTyped" @keydown.esc="leavePath" @blur="leaveUnchanged" />
      <div v-else data-testid="picker-path" role="button" tabindex="0" @click="typePath" @keydown.enter.prevent="typePath" class="cursor-text hover:border-iolite/50 flex-1 min-w-0 px-3 py-1.5 rounded border border-warm-200 dark:border-warm-700 bg-warm-50 dark:bg-warm-900 font-mono kt-text-caption flex items-start" :title="signsShown(current?.path)" :aria-label="`${t('studio.picker.typePath')}: ${signsShown(current?.path)}`">
        <span v-if="pathParts.head" data-testid="picker-path-head" dir="rtl" class="min-w-0 shrink truncate"
          ><bdi dir="ltr">{{ signsShown(pathParts.head) }}</bdi></span
        >
        <span data-testid="picker-path-tail" class="min-w-0 max-w-full shrink-0 break-words whitespace-normal">{{ signsShown(pathParts.tail) }}</span>
      </div>
      <KButton v-if="current" size="sm" icon="i-carbon-folder-add" data-testid="picker-new-folder" @click="nameFolder">
        {{ t("studio.picker.newFolder") }}
      </KButton>
    </div>

    <div v-else class="mb-3">
      <p class="mb-2 kt-text-caption text-warm-500">
        {{ t("workspaceResume.remotePathHint", { node: onNode }) }}
      </p>
      <input v-model="selectedPath" data-testid="remote-workspace-path" class="w-full rounded border border-warm-300 bg-white px-3 py-2 font-mono kt-text-body text-warm-800 outline-none focus:border-iolite dark:border-warm-700 dark:bg-warm-900 dark:text-warm-100" :placeholder="t('workspaceResume.remotePathPlaceholder')" @keydown.enter="pick(selectedPath)" />
    </div>

    <div v-if="error" class="mb-3 px-3 py-2 rounded bg-coral/10 text-coral-shadow dark:text-coral-light kt-text-caption border border-coral/20">
      {{ error }}
    </div>

    <div v-if="!unlisted" class="relative min-h-24" :aria-busy="loading">
      <!-- Roots view -->
      <div v-if="!current" :class="['flex flex-col gap-0.5 max-h-[min(24rem,calc(100dvh-13rem))] overflow-y-auto transition-opacity', showLoading && 'opacity-50']">
        <div class="kt-text-micro text-warm-500 font-medium">
          {{ t("studio.picker.allowedRoots") }}
        </div>
        <button v-for="r in roots" :key="r.path" :disabled="isBlocked(r.path)" :class="['text-left px-3 py-2 [@media(pointer:fine)]:py-0.5 rounded border transition-colors', isBlocked(r.path) ? 'opacity-50 cursor-not-allowed border-transparent' : 'border-transparent hover:bg-warm-50 dark:hover:bg-warm-800']" @click="browseTo(r.path)">
          <div class="flex items-start gap-2 min-w-0">
            <div class="i-carbon-folder text-amber shrink-0 mt-0.5" />
            <div class="min-w-0 flex-1 flex items-baseline gap-2">
              <span data-testid="entry-name" class="min-w-0 font-medium kt-text-body text-warm-800 dark:text-warm-200 break-words">{{ signsShown(r.name) }}</span>
              <PathText v-if="r.path !== r.name" data-testid="entry-path" class="flex-1 kt-text-caption text-warm-500 font-mono" :path="r.path" />
            </div>
          </div>
        </button>
        <div v-if="!loading && !roots.length" class="kt-text-body text-warm-500 py-6 text-center">
          {{ t("studio.picker.noRoots") }}
        </div>
      </div>

      <!-- Directory view -->
      <div v-else :class="['flex flex-col gap-0.5 max-h-[min(24rem,calc(100dvh-13rem))] overflow-y-auto transition-opacity', showLoading && 'opacity-50']">
        <div v-if="naming" class="flex items-center gap-2 pl-3 pr-1 py-1 shrink-0">
          <span class="i-carbon-folder-add text-amber shrink-0" />
          <input ref="folderInput" v-model="folderName" data-testid="picker-folder-name" class="flex-1 min-w-0 rounded border border-warm-300 bg-white px-2 py-1 kt-text-body text-warm-800 outline-none focus:border-iolite dark:border-warm-700 dark:bg-warm-900 dark:text-warm-100" :placeholder="t('studio.picker.folderName')" :aria-label="t('studio.picker.folderName')" @keydown.enter.prevent="makeFolder" @keydown.esc="leaveNaming" />
          <KButton size="sm" data-testid="picker-make-folder" :disabled="making || !folderName.trim()" @click="makeFolder">{{ t("studio.picker.makeFolder") }}</KButton>
        </div>
        <div v-for="d in directories" :key="d.path" class="relative flex flex-col shrink-0">
          <button :disabled="isBlocked(d.path)" :class="['text-left pl-3 pr-10 py-2 [@media(pointer:fine)]:py-0.5 rounded border transition-colors', isBlocked(d.path) ? 'opacity-50 cursor-not-allowed border-transparent' : selectedPath === d.path ? 'border-iolite bg-iolite/10 dark:bg-iolite/15' : 'border-transparent hover:bg-warm-50 dark:hover:bg-warm-800']" @click="select(d.path)" @dblclick="browseTo(d.path)">
            <div class="flex items-start gap-2 min-w-0">
              <div class="i-carbon-folder text-amber shrink-0 mt-0.5" />
              <div class="min-w-0 flex-1">
                <div data-testid="entry-name" class="font-medium kt-text-body text-warm-800 dark:text-warm-200 break-words">{{ signsShown(d.name) }}</div>
              </div>
            </div>
          </button>
          <button v-if="!isBlocked(d.path)" type="button" class="absolute right-1 inset-y-0.5 w-8 flex items-center justify-center rounded text-warm-400 hover:text-iolite hover:bg-iolite/10" :title="t('studio.picker.open', { name: signsShown(d.name) })" :aria-label="t('studio.picker.open', { name: signsShown(d.name) })" data-testid="entry-open" @click="browseTo(d.path)"><span class="i-carbon-chevron-right" aria-hidden="true" /></button>
        </div>
        <div v-if="!loading && !directories.length && !naming" class="kt-text-body text-warm-500 py-6 text-center">
          {{ t("studio.picker.noSubdirs") }}
          <p v-if="files" class="mt-1 mb-0" data-testid="picker-files">{{ t("studio.picker.files", { n: files }) }}</p>
        </div>
        <p v-else-if="!loading && files" class="m-0 px-3 py-1.5 kt-text-caption text-warm-500" data-testid="picker-files">{{ t("studio.picker.files", { n: files }) }}</p>
      </div>

      <!-- Lies over whatever is listed and lets clicks through, so another folder can still be chosen. -->
      <div v-if="showLoading" role="status" aria-live="polite" data-testid="picker-loading" class="absolute inset-0 flex items-center justify-center pointer-events-none">
        <span class="flex items-center gap-2 px-3 py-2 rounded-md border border-warm-200 dark:border-warm-700 bg-white dark:bg-warm-900 shadow-sm kt-text-body text-warm-600 dark:text-warm-300">
          <span class="i-carbon-circle-dash animate-spin shrink-0" />
          {{ t("studio.picker.loading") }}
        </span>
      </div>
    </div>

    <template #footer>
      <div class="flex justify-between gap-2">
        <KButton @click="close">{{ t("studio.common.cancel") }}</KButton>
        <KButton variant="primary" :disabled="loading || !(selectedPath || typed.trim()) || isBlocked(selectedPath)" @click="pickChosen">
          {{ selectedName ? t("studio.picker.use", { name: selectedName }) : t("studio.picker.selectHighlighted") }}
        </KButton>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue"
import { ElDialog } from "element-plus"

import PathText from "@/design/PathText.vue"
import KButton from "@/design/PickerButton.vue"
import { baseName, folderIn } from "@/design/format/paths"
import { folderAbove, folderOfProjects, keepLastFolder, lastFolder } from "@/design/dialog/startFolder"
import { useHostsStore } from "@/platform/hosts/hosts"
import { filesAPI } from "@/platform/api/api"
import { pickFolderNative } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  /** Path to start at; without one the last place, beside the newest projects, or the roots. */
  initialPath: { type: String, default: "" },
  /** The machine whose folders are listed; this server without one. */
  onNode: { type: String, default: "" },
  /** What the folder is for; "Choose a folder" without one. */
  title: { type: String, default: "" },
  /** Each purpose remembers its last place. */
  purpose: { type: String, default: "folder" },
})

const emit = defineEmits(["update:modelValue", "pick"])

const { t } = useI18n()
const hosts = useHostsStore()
const remote = computed(() => Boolean(props.onNode && props.onNode !== "_host"))
const title = computed(() => [props.title || t("studio.picker.title"), ...(remote.value ? [props.onNode] : [])].join(" · "))

const localOpen = ref(false)
const loading = ref(false)
const showLoading = ref(false)
const error = ref("")
const current = ref(null)
const parent = ref(null)
const roots = ref([])
const directories = ref([])
// How many files the folder has, which are not listed.
const files = ref(0)
const selectedPath = ref("")
const blocked = ref([])
// Whether that machine does not list its folders, and the path is only typed.
const unlisted = ref(false)

// The path in the bar while it is typed, and the name of a folder to make.
const typing = ref(false)
const typed = ref("")
const pathInput = ref(null)
const naming = ref(false)
const folderName = ref("")
const making = ref(false)
const folderInput = ref(null)

// The hint waits a moment so listings that answer quickly do not flash it.
const HINT_DELAY_MS = 250
let hintTimer = null

const pathParts = computed(() => {
  const path = current.value?.path || ""
  if (!path) return { head: "", tail: t("studio.picker.chooseRoot") }
  const cut = Math.max(path.lastIndexOf("\\"), path.lastIndexOf("/"))
  if (cut < 0) return { head: "", tail: path }
  return { head: path.slice(0, cut + 1), tail: path.slice(cut + 1) }
})

// A path that is being typed names no folder yet.
const selectedName = computed(() => (typed.value.trim() ? "" : baseName(selectedPath.value)))

// The latest listing request and the path it asked for.
let request = null
let requestedPath = null
// The folder the dialog began in, or the one that is open when a choice is made.
let beganIn = ""

watch(
  () => props.modelValue,
  async (v) => {
    if (v && (await openNative())) return
    localOpen.value = v
    if (v) {
      await open()
    }
  },
  { immediate: true },
)

/** Use the OS folder dialog when this machine's own filesystem is being browsed; ``false`` means show the web picker. */
async function openNative() {
  if (remote.value || hosts.activeHost) return false
  const picked = await pickFolderNative({
    title: title.value,
    defaultPath: (props.initialPath || "").trim(),
  })
  if (picked === undefined) return false
  if (picked) emit("pick", picked)
  emit("update:modelValue", false)
  return true
}

watch(localOpen, (v) => {
  if (!v) {
    keepWhereOneWas()
    request?.abort()
    clearHintTimer()
  }
  if (v !== props.modelValue) emit("update:modelValue", v)
})

onBeforeUnmount(() => {
  request?.abort()
  clearHintTimer()
})

async function open() {
  const initial = (props.initialPath || "").trim()
  cancelRequest()
  error.value = ""
  current.value = null
  parent.value = null
  roots.value = []
  directories.value = []
  selectedPath.value = ""
  typing.value = naming.value = unlisted.value = false
  typed.value = ""
  blocked.value = []
  let listed = initial ? await browseTo(initial) : await browseUsual()
  if (listed === false) listed = await browseTo(null)
  if (listed === false && remote.value) {
    unlisted.value = true
    selectedPath.value = initial
  }
  beganIn = current.value?.path || ""
}

/** Who looked around and took nothing goes on there the next time. */
function keepWhereOneWas() {
  const path = current.value?.path
  if (path && path !== beganIn) keepLastFolder(props.purpose, props.onNode, path)
}

/** Begin in the last place, or beside the newest projects; false where neither can be listed. */
async function browseUsual() {
  const last = lastFolder(props.purpose, props.onNode)
  const listed = last ? await browseTo(last) : false
  if (listed !== false) return listed
  cancelRequest()
  const { signal } = (request = new AbortController())
  requestedPath = undefined
  beginLoading()
  const beside = await folderOfProjects(props.onNode).catch(() => "")
  if (signal.aborted) return undefined
  endLoading()
  return beside ? browseTo(beside) : false
}

/** Stop waiting for the latest listing; its answer, should one still come, is dropped. */
function cancelRequest() {
  request?.abort()
  endLoading()
}

function beginLoading() {
  loading.value = true
  clearHintTimer()
  hintTimer = setTimeout(() => {
    hintTimer = null
    showLoading.value = true
  }, HINT_DELAY_MS)
}

function clearHintTimer() {
  if (hintTimer !== null) {
    clearTimeout(hintTimer)
    hintTimer = null
  }
}

function endLoading() {
  clearHintTimer()
  loading.value = false
  showLoading.value = false
}

/** List ``path``, or the roots without one. Resolves whether that worked, ``undefined`` when a later request replaced it. */
async function browseTo(path) {
  if (loading.value && path === requestedPath) return undefined
  if (isBlocked(path)) return undefined
  cancelRequest()
  request = new AbortController()
  requestedPath = path
  const { signal } = request
  beginLoading()
  error.value = ""
  try {
    const data = await filesAPI.browseDirectories(path, { signal, node: props.onNode })
    if (signal.aborted) return undefined
    current.value = data.current || null
    parent.value = data.parent || null
    roots.value = data.roots || []
    directories.value = data.directories || []
    files.value = data.files || 0
    selectedPath.value = data.current?.path || ""
    blocked.value = []
    typing.value = naming.value = false
    typed.value = ""
    return true
  } catch (err) {
    if (signal.aborted) return undefined
    error.value = err?.response?.data?.detail || err?.message || String(err)
    if (path) {
      if (!blocked.value.includes(path)) blocked.value = [...blocked.value, path]
      if (selectedPath.value === path) selectedPath.value = current.value?.path || ""
    }
    return false
  } finally {
    if (!signal.aborted) endLoading()
  }
}

async function typePath() {
  typed.value = current.value?.path || ""
  typing.value = true
  await nextTick()
  pathInput.value?.focus()
  pathInput.value?.select()
}

/** Escape gives up what was typed, and closes the dialog only where nothing was. */
function leavePath(event) {
  if (!typing.value && !typed.value) return
  event.stopPropagation()
  typing.value = false
  typed.value = ""
  error.value = ""
}

function leaveUnchanged() {
  if (typed.value.trim() === (current.value?.path || "")) typing.value = false
}

/** Open the typed folder; resolves to whether that worked. Windows copies a path in quotes. */
function goTyped() {
  const path = typed.value.trim().replace(/^"(.*)"$/, "$1")
  if (!path) return false
  // Another try may find what was not there before.
  blocked.value = blocked.value.filter((one) => one !== path)
  return browseTo(path)
}

async function pickChosen() {
  const written = typed.value.trim()
  if (written && written !== current.value?.path && !(await goTyped())) return
  pick(selectedPath.value)
}

async function nameFolder() {
  folderName.value = ""
  naming.value = true
  await nextTick()
  folderInput.value?.focus()
}

function leaveNaming(event) {
  event.stopPropagation()
  naming.value = false
}

/** Make the named folder in the open one and open it. */
async function makeFolder() {
  const name = folderName.value.trim()
  if (!name || making.value) return
  const { path } = current.value
  const made = folderIn(path, name)
  making.value = true
  error.value = ""
  try {
    await (remote.value ? filesAPI.at(props.onNode) : filesAPI).makeFolder(made)
    if (current.value?.path === path) await browseTo(made)
  } catch (err) {
    error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    making.value = false
  }
}

/** Whether a folder failed to open in this listing; it stays listed but cannot be chosen. */
function isBlocked(path) {
  return Boolean(path) && blocked.value.includes(path)
}

/** Highlight a listed folder, or fall back to the current folder when the highlighted one is clicked again. */
function select(path) {
  if (isBlocked(path)) return
  if (path !== requestedPath) cancelRequest()
  selectedPath.value = selectedPath.value === path ? current.value?.path || "" : path
}

function pick(path) {
  if (!path || isBlocked(path)) return
  keepLastFolder(props.purpose, props.onNode, folderAbove(path) || path)
  beganIn = current.value?.path || ""
  emit("pick", path)
  close()
}

function close() {
  localOpen.value = false
}
</script>
