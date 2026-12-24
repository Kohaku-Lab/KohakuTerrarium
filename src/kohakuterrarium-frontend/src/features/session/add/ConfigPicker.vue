<template>
  <div class="kt-v2-edge flex flex-col min-h-0 rounded-xl border overflow-hidden" :data-test="`add-picker-${kind}`">
    <div class="kt-v2-line shrink-0 flex items-center gap-2 px-3 h-9 border-b">
      <span class="i-carbon-search text-warm-400" />
      <input v-model="query" class="flex-1 min-w-0 bg-transparent border-none kt-text-body outline-none text-warm-800 dark:text-warm-100 placeholder:text-warm-500" :placeholder="t('add.filter')" />
      <span v-if="rows.length" class="kt-text-caption font-mono text-warm-400">{{ filtered.length }}</span>
    </div>
    <div class="flex-1 min-h-0 overflow-y-auto py-1">
      <div v-if="loading" class="px-3 py-6 text-center kt-text-caption text-warm-400">{{ t("add.loading") }}</div>
      <div v-else-if="error" class="px-3 py-4 kt-text-caption text-coral" role="alert">{{ error }}</div>
      <div v-else-if="!filtered.length" class="px-3 py-6 text-center kt-text-caption text-warm-400">
        {{ t(rows.length ? "add.noConfigs" : auth.mayChangeHost ? "add.noneInstalled" : "add.askForInstall") }}
        <button v-if="!rows.length && auth.mayChangeHost" type="button" class="block mx-auto mt-1 min-h-8 bg-transparent border-none kt-text-body text-iolite hover:underline" data-test="add-library" @click="openLibrary">{{ it("setup.library") }}</button>
      </div>
      <button v-for="r in filtered" :key="r.path" type="button" class="w-full text-left px-3 py-2 flex items-start gap-2.5 hover:bg-warm-200/60 dark:hover:bg-warm-800/60" :class="modelValue === r.path ? 'bg-iolite/10' : ''" :data-test="`add-config-${r.name}`" @click="$emit('update:modelValue', r.path)">
        <span class="kt-v2-b mt-0.5 w-3.5 h-3.5 rounded-full border-2 shrink-0" :class="modelValue === r.path ? 'border-iolite bg-iolite-mark' : 'border-warm-300 dark:border-warm-600'" />
        <span class="min-w-0 flex-1">
          <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100 truncate">{{ r.name }}</span>
          <span v-if="r.description" class="kt-text-caption text-warm-500 line-clamp-2">{{ r.description }}</span>
          <PathText class="kt-text-micro font-mono text-warm-400" :path="r.path" />
          <span v-if="r.from_here" class="block kt-text-caption text-warm-500" :data-test="`add-brings-${r.name}`">{{ it(r.installs ? "machine.brings.package" : "machine.brings.creature", { package: r.installs, machine: onNode }) }}</span>
        </span>
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import PathText from "@/design/PathText.vue"
import { useV2T } from "@/features/session/model/v2Strings"
import { bringCreatures } from "@/features/setup/state"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { configAPI } from "@/platform/api/api"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * A filterable single-choice list of creature configs (`kind="creature"`) or
 * terrarium recipes (`kind="terrarium"`); `modelValue` is the chosen path.
 * `onNode` lists the creature configs for that machine, and says what a start brings there; with `siteRequired`
 * and no `onNode` it lists nothing and asks for a machine. Without any it
 * leads to the library of that machine and emits `left`, or says whom to ask where this account installs nothing.
 */
const props = defineProps({
  kind: { type: String, default: "creature" },
  modelValue: { type: String, default: "" },
  onNode: { type: String, default: "" },
  siteRequired: { type: Boolean, default: false },
})
const emit = defineEmits(["update:modelValue", "picked", "left"])

const t = useV2T()
const { t: it } = useI18n()
const auth = useAuthStore()
const rows = ref([])
const loading = ref(false)
const error = ref("")
const query = ref("")

const filtered = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return rows.value
  return rows.value.filter((r) => `${r.name} ${r.description || ""} ${r.path}`.toLowerCase().includes(q))
})

function openLibrary() {
  useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "browse", machine: props.onNode })
  emit("left")
}

let request = 0
async function load() {
  const id = ++request
  error.value = ""
  if (props.siteRequired && !props.onNode) {
    loading.value = false
    rows.value = []
    error.value = t("add.err.site")
    return
  }
  const list = () => (props.kind === "terrarium" ? configAPI.listTerrariums() : props.onNode ? configAPI.listCreatures({ onNode: props.onNode }) : configAPI.listCreatures())
  loading.value = !rows.value.length
  try {
    let data = await list()
    // A link can open this before the first run has shown its own page.
    if (!data?.length && ["", "_host"].includes(props.onNode) && (await bringCreatures().catch(() => false))) data = await list()
    if (id === request) rows.value = Array.isArray(data) ? data : []
  } catch (err) {
    if (id === request) error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    if (id === request) loading.value = false
  }
}

watch(
  () => props.modelValue,
  (path) => {
    const row = rows.value.find((r) => r.path === path)
    if (row) emit("picked", row)
  },
)
watch(
  () => [props.kind, props.onNode, props.siteRequired],
  () => {
    rows.value = []
    load()
  },
)
useServerChanged(["packages"], load)
onMounted(load)
onBeforeUnmount(() => {
  request += 1
})
</script>
