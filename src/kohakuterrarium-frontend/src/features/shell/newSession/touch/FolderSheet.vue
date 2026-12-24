<template>
  <AppSheet full :depth="depth" :title="title || t('touch.new.where')" body-class="flex flex-col" test-id="new-folder-sheet" @close="$emit('close')" @back="$emit('back')">
    <form class="shrink-0 px-4 pt-3 pb-2 flex items-center gap-2" @submit.prevent="typing ? null : browse(typed.trim())">
      <button v-if="!typing" type="button" class="w-11 h-11 shrink-0 flex items-center justify-center rounded-xl text-warm-600 dark:text-warm-300 active:bg-warm-200/60 dark:active:bg-warm-800 disabled:opacity-40" :disabled="!here" :aria-label="t('touch.new.up')" data-test="new-folder-up" @click="browse(parent)"><span class="i-carbon-arrow-up text-lg" /></button>
      <input ref="pathEl" v-model="typed" class="kt-v2-edge kt-v2-panel flex-1 min-w-0 h-11 px-3 rounded-xl border font-mono text-base text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite" :placeholder="t('touch.new.path')" :aria-label="t('touch.new.path')" autocapitalize="off" autocomplete="off" autocorrect="off" spellcheck="false" enterkeyhint="go" data-test="new-folder-path" />
    </form>
    <div class="flex-1 min-h-0 overflow-y-auto overscroll-contain pb-2" :aria-busy="loading">
      <template v-if="offered.length">
        <h3 :class="CAP">{{ t("touch.new.projects") }}</h3>
        <button v-for="p in offered" :key="p.id" type="button" :class="ROW" :data-test="`new-project-${p.name}`" @click="$emit('pick', p.path)">
          <span class="i-carbon-folder-details text-[17px] text-warm-500 shrink-0" />
          <span class="flex-1 min-w-0"
            ><span class="block truncate text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100">{{ p.name }}</span
            ><span class="block truncate font-mono text-[12.5px] leading-[18px] text-warm-600 dark:text-warm-400">{{ pathEnd(p.path) }}</span></span
          >
        </button>
      </template>
      <template v-if="!typing">
        <h3 :class="CAP">{{ here ? t("touch.new.inside", { name: nameOf(here) }) : node === "_host" ? t("touch.new.computer") : node }}</h3>
        <p v-if="error" class="m-0 px-4 py-3 text-sm text-coral-shadow dark:text-coral-light break-words" role="alert" data-test="new-folder-error">{{ error }}</p>
        <button v-for="d in folders" :key="d.path" type="button" :class="ROW" :data-test="`new-dir-${d.name}`" @click="browse(d.path)">
          <span class="i-carbon-folder text-[17px] text-amber shrink-0" />
          <span class="flex-1 min-w-0 break-words text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100">{{ d.name }}</span>
          <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
        </button>
        <p v-if="loading && !folders.length" class="m-0 px-4 py-6 text-center text-sm text-warm-500">{{ t("touch.session.loading") }}</p>
        <p v-else-if="!folders.length && !error" class="m-0 px-4 py-6 text-center text-sm text-warm-500">{{ t("touch.new.noFolders") }}</p>
      </template>
      <p v-else class="m-0 px-4 py-3 text-sm text-warm-600 dark:text-warm-400">{{ t("touch.new.remote") }}</p>
    </div>
    <template #footer>
      <button type="button" class="w-full min-h-[46px] px-4 rounded-[11px] bg-iolite text-white active:bg-iolite-shadow text-[15.5px] font-medium flex items-center justify-center whitespace-nowrap disabled:opacity-40" :disabled="!target" data-test="new-folder-use" @click="$emit('pick', target)">
        <span class="truncate">{{ target ? t("touch.new.use", { name: nameOf(target) }) : t("touch.new.pickFolder") }}</span>
      </button>
    </template>
  </AppSheet>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { baseName } from "@/features/history/list/historyRows"
import { pathEnd } from "@/features/shell/waiting/approval"
import { filesAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The folder a session works in: a project, or any folder reached by tapping
 * into it or typing its path, on the machine `node`. One that cannot list its
 * folders takes a typed path. `pick` gives the path.
 */
const props = defineProps({
  initial: { type: String, default: "" },
  projects: { type: Array, default: () => [] },
  node: { type: String, default: "_host" },
  title: { type: String, default: "" },
  depth: { type: Number, default: 2 },
})
defineEmits(["pick", "close", "back"])

const ROW = "kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 py-2 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800"
const CAP = "m-0 min-h-9 flex items-end px-4 pb-1.5 text-xs font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400"

const { t } = useI18n()
const typed = ref(props.initial)
const pathEl = ref(null)
const here = ref("")
const parent = ref(null)
const folders = ref([])
const loading = ref(false)
/** The other machine did not list its folders: the path is typed. */
const typing = ref(false)
const error = ref("")
let request = null

const nameOf = (path) => baseName(path) || path
// The end of a long path says where one is.
watch(here, async () => {
  await nextTick()
  if (pathEl.value) pathEl.value.scrollLeft = pathEl.value.scrollWidth
})
// Projects are offered where one starts to look, not in every folder below.
const offered = computed(() => (!here.value || here.value === props.initial ? props.projects : []))
const target = computed(() => typed.value.trim())

/** Go into `path`, or to the roots without one; false when it cannot be listed. */
async function browse(path) {
  request?.abort()
  const mine = (request = new AbortController())
  loading.value = true
  error.value = ""
  try {
    const data = await filesAPI.browseDirectories(path || null, { signal: mine.signal, node: props.node })
    if (mine.signal.aborted) return true
    here.value = data.current?.path || ""
    parent.value = data.parent || null
    folders.value = (here.value ? data.directories : data.roots) || []
    typed.value = here.value
    return true
  } catch (err) {
    if (mine.signal.aborted) return true
    error.value = err?.response?.data?.detail || err?.message || String(err)
    return false
  } finally {
    if (!mine.signal.aborted) loading.value = false
  }
}

onMounted(async () => {
  if (props.initial && (await browse(props.initial))) return
  if (!(await browse(null)) && props.node !== "_host") {
    typing.value = true
    typed.value = props.initial
  }
})
onBeforeUnmount(() => request?.abort())
</script>
