<template>
  <div class="flex flex-col" data-test="folder-browser">
    <div v-if="remote" :class="NOTE">{{ t("touch.files.remote") }}</div>
    <template v-else>
      <div class="kt-v2-line shrink-0 flex items-center gap-2 px-3.5 py-2 border-b">
        <button type="button" :class="ACTION" class="!h-11 disabled:opacity-40" :disabled="!canGoUp" :aria-label="t('touch.new.up')" data-test="folder-up" @click="up"><span class="i-carbon-arrow-up text-lg" /></button>
        <span class="flex-1 min-w-0 truncate text-left font-mono text-[13.5px] text-warm-700 dark:text-warm-300" dir="rtl" data-test="folder-here"
          ><bdi>{{ hereName }}</bdi></span
        >
      </div>
      <div ref="listEl" class="flex-1 min-h-0 overflow-y-auto overscroll-contain pb-4" :aria-busy="loading">
        <div v-if="entries.length > MANY" class="px-3.5 pt-3"><input v-model="filter" class="kt-v2-edge kt-v2-panel w-full h-11 px-3 rounded-xl border text-base text-warm-800 dark:text-warm-100 placeholder-warm-400 focus:outline-none focus:border-iolite" :placeholder="t('touch.files.filter')" :aria-label="t('touch.files.filter')" autocapitalize="off" autocomplete="off" autocorrect="off" spellcheck="false" data-test="folder-filter" /></div>
        <p v-if="error" :class="NOTE" class="!text-coral-shadow dark:!text-coral-light break-words" role="alert">{{ error }}</p>
        <p v-else-if="loading && !entries.length" :class="NOTE">{{ t("touch.session.loading") }}</p>
        <p v-else-if="!found.length" :class="NOTE">{{ t("touch.files.nothingHere") }}</p>
        <button v-for="entry in found.slice(0, MAX)" :key="entry.path" type="button" :class="ROW" :data-test="`entry-${entry.name}`" @click="open(entry)">
          <span class="text-[17px] shrink-0" :class="entry.type === 'directory' ? 'i-carbon-folder text-amber' : 'i-carbon-document text-warm-500'" />
          <span class="flex-1 min-w-0 break-words text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100">{{ entry.name }}</span>
          <span v-if="entry.type === 'directory'" class="i-carbon-chevron-right text-warm-400 shrink-0" />
        </button>
        <p v-if="found.length > MAX" :class="NOTE">{{ t("touch.files.more", { n: MAX }) }}</p>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"

import { baseName } from "@/components/session-v2/model/workspace/languageOf"
import { sortedChildren } from "@/components/session-v2/model/workspace/treeRows"
import { fullPath, pathBelow, pathKey } from "@/components/session-v2/touch/files/changes"
import { ACTION, NOTE, ROW } from "@/components/session-v2/touch/files/look"
import { filesAPI } from "@/utils/api"
import { useI18n } from "@/utils/i18n"

/**
 * The files of the `folders` creatures work in, one folder at a time; it does
 * not lead out of them. `open` gives `{ path, folder }` of the tapped file.
 */
const props = defineProps({ folders: { type: Array, required: true } })
const emit = defineEmits(["open"])

const MANY = 30
const MAX = 400

const { t } = useI18n()
const folder = ref(null)
const here = ref("")
const entries = ref([])
const filter = ref("")
const loading = ref(false)
const error = ref("")
const listEl = ref(null)
let request = 0

const local = computed(() => props.folders.filter((f) => f.pwd && f.node === "_host"))
const remote = computed(() => !local.value.length)
const atTop = computed(() => !!folder.value && pathKey(here.value) === pathKey(fullPath("", folder.value.pwd)))
const canGoUp = computed(() => !!folder.value && (!atTop.value || local.value.length > 1))
const hereName = computed(() => {
  if (!folder.value) return ""
  const top = baseName(folder.value.pwd)
  return atTop.value ? top : `${top}/${pathBelow(folder.value.pwd, here.value)}`
})
const found = computed(() => {
  const words = filter.value.trim().toLowerCase()
  return words ? entries.value.filter((entry) => entry.name.toLowerCase().includes(words)) : entries.value
})

async function show(path) {
  const mine = ++request
  loading.value = true
  error.value = ""
  try {
    const node = await filesAPI.getTree(path, 1)
    if (mine !== request) return
    here.value = fullPath("", path)
    entries.value = sortedChildren(node)
    filter.value = ""
    await nextTick()
    if (listEl.value) listEl.value.scrollTop = 0
  } catch (err) {
    if (mine === request) error.value = err?.response?.data?.detail || err?.message || String(err)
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
  entries.value = local.value.map((f) => ({ name: f.pwd, path: f.pwd, type: "directory", folder: f }))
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

watch(
  () => local.value.map((f) => f.pwd).join("\n"),
  () => {
    if (local.value.length > 1) return showFolders()
    folder.value = local.value[0] || null
    if (folder.value) void show(folder.value.pwd)
  },
  { immediate: true },
)
</script>
