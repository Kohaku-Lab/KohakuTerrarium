<template>
  <div v-if="isCompact" class="kt-tap kt-v2-canvas h-full flex flex-col min-h-0" data-settings-layout>
    <TouchPage v-if="!showList && current" :title="inner?.title || sectionLabel(current)" :scroll="current.width !== 'fill'" test-id="settings-page" @back="leavePage"><slot /></TouchPage>
    <nav v-else class="flex-1 min-h-0 overflow-y-auto" :aria-label="t('common.settings')" data-settings-nav>
      <div class="px-4 pt-3 pb-1">
        <el-input v-model="query" size="small" clearable :placeholder="t('settings.nav.search')" :aria-label="t('settings.nav.search')" data-settings-search @keydown.esc="query = ''">
          <template #prefix><span class="i-carbon-search" /></template>
        </el-input>
      </div>
      <template v-for="group in shown" :key="group.id">
        <div class="px-4 pt-4 pb-1 kt-text-micro text-warm-400">{{ groupLabel(group) }}</div>
        <button v-for="section in group.sections" :key="section.id" type="button" class="kt-v2-line border-x-0 border-t-0 w-full min-h-14 flex items-center gap-3 px-4 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-section="section.id" @click="pick(section.id)">
          <span :class="section.icon" class="kt-text-title text-warm-500 shrink-0" />
          <span class="flex-1 min-w-0 kt-text-emphasis text-warm-800 dark:text-warm-100"
            >{{ sectionLabel(section) }}<span v-if="noteOf(section)" class="block kt-text-caption font-normal text-warm-500" :data-note="section.id">{{ noteOf(section) }}</span></span
          >
          <span v-if="badgeOf(section)" class="w-1.5 h-1.5 rounded-full bg-amber shrink-0" :data-badge="section.id" />
          <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
        </button>
      </template>
      <template v-if="outside.length">
        <div class="px-4 pt-4 pb-1 kt-text-micro text-warm-400">{{ t("find.elsewhere") }}</div>
        <button v-for="entry in outside" :key="entry.id" type="button" class="kt-v2-line border-x-0 border-t-0 w-full min-h-14 flex items-center gap-3 px-4 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-elsewhere="entry.id" @click="entry.run()">
          <EntryIcon :entry="entry" class="kt-text-title text-warm-500 w-5"><slot name="face" :entry="entry" /></EntryIcon>
          <span class="flex-1 min-w-0 kt-text-emphasis text-warm-800 dark:text-warm-100">{{ entry.label }}</span>
          <span class="i-carbon-arrow-up-right text-warm-400 shrink-0" />
        </button>
      </template>
      <p v-if="nothing" class="px-4 py-6 text-center kt-text-body text-warm-400">{{ t("settings.nav.empty") }}</p>
      <SettingsDevice v-if="device && !query" />
    </nav>
  </div>

  <div v-else ref="rootEl" class="kt-tap kt-v2-canvas kt-pane h-full flex min-h-0" data-settings-layout>
    <nav v-show="!narrow || showList || !current" class="kt-v2-panel kt-v2-edge flex flex-col gap-0.5 p-3 overflow-y-auto" :class="narrow ? 'flex-1 min-w-0' : 'w-70 shrink-0 border-r'" :aria-label="t('common.settings')" data-region data-settings-nav>
      <el-input v-model="query" size="small" clearable class="mb-1 kt-settings-search" :placeholder="t('settings.nav.search')" :aria-label="t('settings.nav.search')" data-settings-search @keydown.esc="query = ''">
        <template #prefix><span class="i-carbon-search" /></template>
      </el-input>
      <template v-for="group in shown" :key="group.id">
        <div class="px-3 pt-3 pb-1 kt-text-micro text-warm-400">{{ groupLabel(group) }}</div>
        <button v-for="section in group.sections" :key="section.id" type="button" class="shrink-0 min-h-9 px-3 py-1.5 rounded-lg flex items-center gap-2.5 kt-text-body text-left transition-colors" :class="section.id === modelValue ? 'bg-iolite/10 text-iolite dark:text-iolite-light font-medium' : 'text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800'" :aria-current="section.id === modelValue ? 'page' : null" :data-region-start="section.id === modelValue ? '' : null" :data-section="section.id" @click="pick(section.id)">
          <span :class="section.icon" class="shrink-0" />
          <span class="flex-1 min-w-0"
            >{{ sectionLabel(section) }}<span v-if="noteOf(section)" class="block kt-text-caption font-normal text-warm-500" :data-note="section.id">{{ noteOf(section) }}</span></span
          >
          <span v-if="badgeOf(section)" class="w-1.5 h-1.5 rounded-full bg-amber shrink-0" :data-badge="section.id" />
        </button>
      </template>
      <template v-if="outside.length">
        <div class="px-3 pt-3 pb-1 kt-text-micro text-warm-400">{{ t("find.elsewhere") }}</div>
        <button v-for="entry in outside" :key="entry.id" type="button" class="min-h-9 px-3 py-1.5 rounded-lg flex items-center gap-2.5 kt-text-body text-left text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800 transition-colors" :title="entry.description" :data-elsewhere="entry.id" @click="entry.run()">
          <EntryIcon :entry="entry" class="w-4"><slot name="face" :entry="entry" /></EntryIcon>
          <span class="flex-1 min-w-0">{{ entry.label }}</span>
          <span class="i-carbon-arrow-up-right text-warm-400 shrink-0" />
        </button>
      </template>
      <p v-if="nothing" class="px-3 py-4 kt-text-caption text-warm-400">{{ t("settings.nav.empty") }}</p>
    </nav>
    <div v-show="!narrow || (!showList && current)" class="flex-1 min-w-0 flex flex-col">
      <header v-if="narrow && current" class="kt-v2-chrome kt-v2-line shrink-0 h-10 flex items-center gap-1 px-2 border-b">
        <button type="button" class="w-7 h-7 shrink-0 rounded-md flex items-center justify-center text-warm-500 hover:text-warm-800 dark:hover:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-700/50" :title="t('common.settings')" :aria-label="t('common.settings')" data-settings-list @click="showList = true"><span class="i-carbon-arrow-left" /></button>
        <h2 class="min-w-0 truncate kt-text-body font-semibold text-warm-800 dark:text-warm-100">{{ sectionLabel(current) }}</h2>
      </header>
      <div class="flex-1 min-h-0" :class="current?.width === 'fill' ? 'flex flex-col overflow-hidden' : 'overflow-y-auto [scrollbar-gutter:stable]'" data-region><slot /></div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import { useNarrow } from "@/design/split/useNarrow"
import SettingsDevice from "@/features/settings/layout/SettingsDevice.vue"
import { provideInnerPage } from "@/state/settings/innerPage"
import TouchPage from "@/features/phone/TouchPage.vue"
import EntryIcon from "@/features/find/EntryIcon.vue"
import { LOOSE, score } from "@/features/find/match"
import { sectionEntry } from "@/features/find/sections"
import { useDensity } from "@/platform/device/useDensity"
import { consumeDirectOpen } from "@/state/settings/settingsNav"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  groups: { type: Array, required: true },
  modelValue: { type: String, default: "" },
  revealRequest: { type: Number, default: 0 },
  // On a phone, ends the list with the host this device is connected to and the admin page.
  device: { type: Boolean, default: false },
  // What a search finds besides the sections: `(text)` → entries with `run`; the slot `face` draws a Gems among them.
  elsewhere: { type: Function, default: () => [] },
})
const emit = defineEmits(["update:modelValue"])

const { t, locale } = useI18n()
const { isCompact } = useDensity()
const query = ref("")
// On a phone the section list is the first screen, unless a section was opened on purpose.
const showList = ref(false)
// A pane of little width shows the list or a section, too.
const rootEl = ref(null)
const narrow = useNarrow(rootEl, 40)
const inner = provideInnerPage()

const current = computed(() => props.groups.flatMap((group) => group.sections).find((section) => section.id === props.modelValue) || null)

const sectionLabel = (section) => (section.labelKey ? t(section.labelKey) : section.label)
const groupLabel = (group) => (group.labelKey ? t(group.labelKey) : group.label)
const badgeOf = (section) => (section.badge ? section.badge() : null)
const noteOf = (section) => section.note?.() || ""

const needle = computed(() => query.value.trim())
const shown = computed(() => {
  if (!needle.value) return props.groups
  const answers = (section, group) => score(sectionEntry(section, group, t, locale.value), needle.value) > LOOSE
  return props.groups.map((group) => ({ ...group, sections: group.sections.filter((section) => answers(section, group)) })).filter((group) => group.sections.length)
})
const outside = computed(() => (needle.value ? props.elsewhere(needle.value) : []))
const nothing = computed(() => !shown.value.length && !outside.value.length)

function leavePage() {
  if (inner.value) inner.value.back()
  else showList.value = true
}

function pick(id) {
  emit("update:modelValue", id)
  showList.value = false
}

// Another section may also stand in for one that is not loaded yet, which nobody asked for.
watch(
  () => props.revealRequest,
  () => {
    showList.value = false
  },
)

onMounted(() => {
  const direct = consumeDirectOpen()
  showList.value = isCompact.value && !direct && !props.revealRequest
})
</script>

<style scoped>
/* The magnifier stands on the line of the names below it. */
.kt-settings-search :deep(.el-input__wrapper) {
  padding-left: 11px;
}
</style>
