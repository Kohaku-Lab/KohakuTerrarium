<template>
  <AppSheet full :depth="2" :title="t('touch.new.who')" body-class="flex flex-col" test-id="new-who-sheet" @close="$emit('close')" @back="$emit('back')">
    <div class="shrink-0 px-4 pt-3 flex flex-col gap-3">
      <div class="kt-v2-edge flex rounded-xl border overflow-hidden" role="radiogroup" :aria-label="t('touch.new.who')">
        <button v-for="k in KINDS" :key="k.id" type="button" role="radio" :aria-checked="shown === k.id" class="flex-1 min-h-11 flex items-center justify-center gap-2 text-sm font-medium whitespace-nowrap" :class="shown === k.id ? 'bg-iolite text-white' : 'text-warm-600 dark:text-warm-300'" :data-test="`new-kind-${k.id}`" @click="shown = k.id"><span :class="k.icon" />{{ t(k.label) }}</button>
      </div>
      <span class="relative">
        <span class="i-carbon-search absolute left-3 top-1/2 -translate-y-1/2 text-warm-400" />
        <input v-model="query" type="search" class="kt-v2-edge kt-v2-panel w-full h-11 pl-9 pr-3 rounded-xl border text-base text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite" :placeholder="t('touch.new.searchWho')" autocapitalize="off" autocomplete="off" spellcheck="false" data-test="new-who-search" />
      </span>
    </div>
    <div class="flex-1 min-h-0 overflow-y-auto overscroll-contain py-2">
      <button v-if="typedPath" type="button" class="kt-v2-line" :class="ROW" data-test="new-who-path" @click="pick(typedPath)">
        <span class="i-carbon-arrow-right text-[17px] text-iolite dark:text-iolite-light shrink-0" />
        <span class="flex-1 min-w-0"
          ><span class="block text-[15.5px] text-warm-800 dark:text-warm-100">{{ t("touch.new.usePath") }}</span
          ><span class="block font-mono text-[13px] text-warm-600 dark:text-warm-400 [overflow-wrap:anywhere]">{{ typedPath }}</span></span
        >
      </button>
      <p v-if="loading" class="m-0 px-4 py-6 text-center text-sm text-warm-500">{{ t("touch.session.loading") }}</p>
      <p v-else-if="error" class="m-0 px-4 py-4 text-sm text-coral-shadow dark:text-coral-light" role="alert">{{ error }}</p>
      <p v-else-if="nothing" class="m-0 px-4 py-6 text-center text-sm text-warm-500">{{ t(rows.length ? "touch.new.nobody" : auth.mayChangeHost ? "touch.new.none" : "touch.new.askForInstall") }}</p>
      <button v-if="empty && auth.mayChangeHost" type="button" class="block mx-auto min-h-11 px-4 bg-transparent border-none text-[15px] text-iolite dark:text-iolite-light" data-test="new-who-library" @click="openLibrary">{{ t("setup.library") }}</button>
      <button v-for="r in found" :key="r.path" type="button" class="kt-v2-line" :class="ROW" :data-test="`new-pick-${r.name}`" @click="pick(r.path)">
        <span class="flex-1 min-w-0">
          <span class="block text-[15.5px] leading-[21px] break-words" :class="r.path === picked ? 'font-semibold text-iolite dark:text-iolite-light' : 'text-warm-800 dark:text-warm-100'">{{ r.name }}</span>
          <span class="text-[13px] leading-[18px] text-warm-600 dark:text-warm-400 line-clamp-2 break-words">{{ r.description || r.path }}</span>
          <span v-if="r.from_here" class="block text-[13px] leading-[18px] text-warm-600 dark:text-warm-400" :data-test="`new-brings-${r.name}`">{{ t(r.installs ? "machine.brings.package" : "machine.brings.creature", { package: r.installs, machine: onNode }) }}</span>
        </span>
        <span v-if="r.path === picked" class="i-carbon-checkmark text-iolite dark:text-iolite-light shrink-0" />
      </button>
    </div>
  </AppSheet>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { configAPI } from "@/platform/api/api"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * Every creature and recipe of the machine to choose from, by name; a path or
 * an @package reference typed in the search is offered as it is. `pick` gives
 * `{ configPath, kind }`.
 */
const props = defineProps({
  kind: { type: String, required: true },
  picked: { type: String, default: "" },
  onNode: { type: String, default: "" },
})
const emit = defineEmits(["pick", "close", "back"])

const ROW = "w-full min-h-14 flex items-center gap-3 px-4 py-2 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800"
const KINDS = [
  { id: "creature", icon: "i-carbon-bot", label: "touch.session.creatures" },
  { id: "terrarium", icon: "i-carbon-network-4", label: "touch.new.recipes" },
]

const auth = useAuthStore()
const { t } = useI18n()
const shown = ref(props.kind)
const query = ref("")
const rows = ref([])
const loading = ref(false)
const error = ref("")

const typedPath = computed(() => {
  const typed = query.value.trim()
  return /^(@[^/]+\/.|[/~\\]|[A-Za-z]:[\\/])/.test(typed) ? typed : ""
})
const found = computed(() => {
  const q = query.value.trim().toLowerCase()
  return q ? rows.value.filter((r) => `${r.name} ${r.description || ""} ${r.path}`.toLowerCase().includes(q)) : rows.value
})

const nothing = computed(() => !loading.value && !error.value && !found.value.length && !typedPath.value)
const empty = computed(() => nothing.value && !rows.value.length)
function openLibrary() {
  useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "browse", machine: props.onNode })
  emit("close")
}

const pick = (configPath) => emit("pick", { configPath, kind: shown.value })

async function load() {
  const kind = shown.value
  error.value = ""
  loading.value = !rows.value.length
  try {
    const list = kind === "terrarium" ? await configAPI.listTerrariums() : await configAPI.listCreatures({ onNode: props.onNode || "_host" })
    if (kind === shown.value) rows.value = Array.isArray(list) ? list : []
  } catch (err) {
    if (kind === shown.value) error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    if (kind === shown.value) loading.value = false
  }
}

watch(
  shown,
  () => {
    rows.value = []
    load()
  },
  { immediate: true },
)
useServerChanged(["packages"], load)
</script>
