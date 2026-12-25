<template>
  <div class="relative h-full shrink-0" :style="shownWidth">
    <nav v-if="isCollapsed" data-region :aria-label="t('keys.rail')" class="kt-rail-pane h-full flex flex-col items-center gap-1 py-3 border-r border-warm-200 dark:border-warm-700 bg-[var(--kt-shell-rail)] dark:bg-warm-800/40 overflow-x-hidden overflow-y-auto scrollbar-none" data-test="rail-collapsed">
      <button class="shrink-0 rounded-full" :title="t('shell.rail.expand')" @click="toggleCollapsed">
        <BrandMark class="w-7 h-7 rounded-full" />
      </button>
      <button class="shrink-0 w-8 h-8 flex items-center justify-center rounded-md text-warm-600 dark:text-warm-500 hover:text-warm-800 dark:hover:text-warm-200 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :title="t('shell.rail.expand')" data-test="rail-expand" @click="toggleCollapsed"><span class="i-carbon-side-panel-open" /></button>
      <div class="w-6 my-1 shrink-0 border-t border-warm-300 dark:border-warm-700" />
      <button class="shrink-0 w-8 h-8 flex items-center justify-center rounded-md text-warm-600 dark:text-warm-500 hover:text-warm-800 dark:hover:text-warm-200 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :title="t('shell.rail.commandPalette')" @click="openPalette"><span class="i-carbon-search" /></button>
      <button class="shrink-0 w-8 h-8 flex items-center justify-center rounded-md bg-iolite text-white hover:bg-iolite-shadow" :title="appMode === 'studio' ? t('studioApp.nav.new') : t('lab.new.title')" :data-control="{ terrarium: 'session.new' }[appMode]" data-test="rail-strip-new" @click="onStripNew"><span class="i-carbon-add-large" /></button>
      <button class="shrink-0 w-8 h-8 flex items-center justify-center rounded-md hover:text-warm-800 dark:hover:text-warm-200 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :class="railView === 'running' ? 'text-iolite' : 'text-warm-600 dark:text-warm-500'" :title="t(railView === 'running' ? 'lab.rail.running' : 'lab.rail.projects.title')" data-test="rail-strip-projects" @click="toggleCollapsed"><span :class="railView === 'running' ? 'i-carbon-activity' : 'i-carbon-folders'" /></button>
      <button v-if="calls.length" class="shrink-0 w-8 h-8 flex items-center justify-center rounded-md hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :class="held ? 'text-amber' : 'text-warm-600 dark:text-warm-500'" :title="waitLine(calls[0], '', t)" :aria-label="t('question.list')" data-test="rail-strip-waiting" @click="openWaiting"><span :class="held ? 'i-carbon-warning-alt' : 'i-carbon-help'" /></button>
      <button v-if="update.running && !update.open" class="shrink-0 w-8 h-8 flex items-center justify-center rounded-md text-iolite hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :title="t('software.progress.line', { percent: update.percent })" data-test="rail-strip-update" @click="update.open = true"><span class="i-carbon-upgrade" /></button>
      <button v-for="item in STRIP" :key="item.id" class="shrink-0 w-8 h-8 flex items-center justify-center rounded-md hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :aria-current="stripActive(item) ? 'page' : undefined" :class="stripActive(item) ? 'text-iolite' : 'text-warm-600 dark:text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :title="t(item.label)" @click="item.app ? goTo(item.app) : openShellTab(item.tab)"><span :class="item.icon" /></button>
      <span class="flex-1" />
      <DesktopStatusChip icon-only class="w-8 h-8 rounded-md text-warm-600 dark:text-warm-500 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" />
      <button class="shrink-0 w-8 h-8 flex items-center justify-center rounded-md text-warm-600 dark:text-warm-500 hover:text-warm-800 dark:hover:text-warm-200 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :title="t('shell.quick.settings')" @click="openShellTab({ kind: 'settings', id: 'settings' })"><span class="i-carbon-settings" /></button>
      <button class="shrink-0 w-8 h-8 flex items-center justify-center rounded-md text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200" :title="theme.dark ? t('shell.rail.themeToLight') : t('shell.rail.themeToDark')" @click="theme.toggle()"><span :class="theme.dark ? 'i-carbon-sun' : 'i-carbon-moon'" /></button>
      <button class="shrink-0 kt-text-micro uppercase tracking-wider text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200 py-1" :title="t('shell.rail.cycleLocale')" :aria-label="`${t('shell.rail.cycleLocale')}: ${LOCALE_DISPLAY_NAMES[locale.current ?? 'en']}`" @click="cycleLocale">{{ locale.current ?? "en" }}</button>
    </nav>
    <nav v-else data-region :aria-label="t('keys.rail')" class="kt-rail-pane h-full flex flex-col border-r border-warm-200 dark:border-warm-700 bg-[var(--kt-shell-rail)] dark:bg-warm-800/40 overflow-hidden">
      <!-- Brand + cluster pill + command palette trigger -->
      <div class="relative flex shrink-0 items-center gap-2 px-3 py-3">
        <BrandMark class="round-left w-7 h-7 rounded-full shrink-0" />
        <!-- The name is there as a whole or not at all. -->
        <span class="kt-text-body flex-1 min-w-0 h-6 leading-6 overflow-hidden flex flex-wrap"
          ><span class="w-0 h-6" /><span class="whitespace-nowrap" data-test="rail-brand"><span class="font-bold text-[var(--kt-color-amber)]">Kohaku</span><span class="font-light text-iolite dark:text-iolite-light">Terrarium</span></span></span
        >
        <SitePill data-test="cluster-pill" @click.stop="togglePopover" />
        <SitePopover class="left-2 right-2" :open="popoverOpen" @close="popoverOpen = false" />
        <button class="i-carbon-search w-4 h-4 text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200" :title="t('shell.rail.commandPalette')" @click="openPalette" />
        <button class="i-carbon-side-panel-close w-4 h-4 text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200" :title="t('shell.rail.collapse')" data-test="rail-collapse" @click="toggleCollapsed" />
      </div>
      <RailAppSwitch class="shrink-0" />

      <div class="flex-1 min-h-0 overflow-y-auto flex flex-col mr-3">
        <StudioRailNav v-if="inStudio" class="shrink-0" />
        <template v-else>
          <RailNav class="shrink-0" />

          <div class="flex shrink-0 items-center gap-1 ml-3 mt-1" data-test="rail-view-switch">
            <button type="button" class="flex-1 px-2 py-1 rounded kt-text-body font-medium" :class="railView === 'projects' ? 'bg-warm-300/60 dark:bg-warm-700 text-warm-800 dark:text-warm-200' : 'text-warm-600 dark:text-warm-400 hover:bg-warm-300/40 dark:hover:bg-warm-700/40'" :aria-pressed="railView === 'projects'" data-test="rail-view-projects" @click="setRailView('projects')">{{ t("lab.rail.view.projects") }}</button>
            <button type="button" class="flex-1 px-2 py-1 rounded kt-text-body font-medium" :class="railView === 'running' ? 'bg-warm-300/60 dark:bg-warm-700 text-warm-800 dark:text-warm-200' : 'text-warm-600 dark:text-warm-400 hover:bg-warm-300/40 dark:hover:bg-warm-700/40'" :aria-pressed="railView === 'running'" data-test="rail-view-running" @click="setRailView('running')">{{ t("lab.rail.view.running") }}</button>
          </div>

          <div class="shrink-0 ml-3 mt-1 border-t border-warm-200 dark:border-warm-700" />

          <UpdateLine class="shrink-0 mx-2 mt-1 rounded" />
          <RailProjects v-if="railView === 'projects'" />
          <RailRunning v-else class="shrink-0" />

          <component :is="group.component" v-for="group in extraRailGroups" :key="group.id" :data-rail-group="group.id" class="shrink-0" />
        </template>
      </div>

      <!-- Footer -->
      <div class="mx-3 shrink-0 border-t border-warm-200 dark:border-warm-700" />
      <div class="flex shrink-0 items-center gap-1 px-1.5 pt-1.5">
        <button class="flex-1 min-w-0 flex items-center gap-2 px-1.5 py-1 rounded-md kt-text-body text-left hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :class="tabs.activeId === 'settings' && !inStudio ? 'text-warm-800 dark:text-warm-200 font-medium' : 'text-warm-600 dark:text-warm-400'" :aria-current="tabs.activeId === 'settings' && !inStudio ? 'page' : undefined" data-test="rail-settings" @click="openShellTab({ kind: 'settings', id: 'settings' })"><span class="i-carbon-settings shrink-0" />{{ t("shell.quick.settings") }}<AuditCount class="ml-auto" /></button>
        <DesktopStatusChip icon-only class="w-7 h-7 rounded-md text-warm-600 dark:text-warm-400 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" />
        <button v-if="auth.isAdmin" class="w-7 h-7 flex items-center justify-center rounded-md text-warm-600 dark:text-warm-400 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :title="t('shell.quick.admin')" data-test="rail-admin" @click="openShellTab({ kind: 'admin', id: 'admin' })"><span class="i-carbon-user-admin" /></button>
      </div>
      <div class="flex shrink-0 items-center justify-between gap-2 px-3 py-1.5">
        <!-- Which server the page works with; opens the list of servers. -->
        <HostChip @open="openHostPicker" />
      </div>
      <div class="flex shrink-0 items-center justify-between gap-2 px-3 py-2">
        <button class="w-9 h-9 sm:w-5 sm:h-5 flex items-center justify-center text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200 rounded sm:rounded-none" :class="theme.dark ? 'i-carbon-sun' : 'i-carbon-moon'" :title="theme.dark ? t('shell.rail.themeToLight') : t('shell.rail.themeToDark')" @click="theme.toggle()" />
        <button class="kt-text-micro uppercase tracking-wider text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200 px-2 -mr-2 py-1 rounded" :title="t('shell.rail.cycleLocale')" :aria-label="`${t('shell.rail.cycleLocale')}: ${LOCALE_DISPLAY_NAMES[locale.current ?? 'en']}`" @click="cycleLocale">
          {{ locale.current ?? "en" }}
        </button>
      </div>
    </nav>

    <NewSessionDialog v-if="newOpen" @close="newOpen = false" />

    <!-- Drag handle — 4px column on the right edge for resize. -->
    <div v-if="!isCollapsed" class="absolute top-0 right-0 h-full w-[4px] cursor-col-resize hover:bg-iolite/30 focus-visible:bg-iolite-mark focus-visible:outline-none" :class="dragging ? 'bg-iolite/50' : ''" :title="t('shell.rail.resize')" :aria-label="t('grip.width', { name: t('keys.rail') })" :aria-description="t('grip.hint')" data-test="rail-grip" v-bind="grip" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import DesktopStatusChip from "@/features/shell/desktop/DesktopStatusChip.vue"
import HostChip from "@/features/accounts/hosts/HostChip.vue"
import AuditCount from "@/features/settings/audit/AuditCount.vue"
import BrandMark from "@/features/shell/macro/BrandMark.vue"
import { NewSessionDialog } from "@/features/shell/newSession/lazyDialog"
import UpdateLine from "@/features/shell/update/UpdateLine.vue"
import RailAppSwitch from "@/features/shell/rail/RailAppSwitch.vue"
import RailNav from "@/features/shell/rail/RailNav.vue"
import RailProjects from "@/features/shell/rail/RailProjects.vue"
import RailRunning from "@/features/shell/rail/RailRunning.vue"
import { setAppMode, useAppMode } from "@/features/shell/rail/useAppMode"
import { useRailView } from "@/features/shell/rail/useRailView"
import { StudioRailNav, goStudio, useGoToApp } from "@/features/shell/rail/useOpenStudio"
import { isPatient } from "@/features/shell/waiting/model"
import { waitLine } from "@/features/shell/waiting/approval"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import SitePill from "@/features/cluster/SitePill.vue"
import SitePopover from "@/features/cluster/SitePopover.vue"
import { COLLAPSED_RAIL_WIDTH, useRailWidth } from "@/features/shell/rail/useRailWidth"
import { useAuthStore } from "@/platform/hosts/auth"
import { useThemeStore } from "@/platform/theme/theme"
import { LOCALE_DISPLAY_NAMES, useLocaleStore } from "@/platform/i18n/locale"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { railGroups } from "@/features/shell/tabs/store/tabKindRegistry"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useUpdateProgressStore } from "@/features/shell/update/store/updateProgress"
import { useI18n } from "@/platform/i18n/i18n"

/** The desktop shell's left rail, full or as a strip of icons. */
const theme = useThemeStore()
const locale = useLocaleStore()
const palette = usePaletteStore()
const tabs = useTabsStore()
const auth = useAuthStore()
const update = useUpdateProgressStore()
const goTo = useGoToApp()
const { appMode } = useAppMode()
const { railView, setRailView } = useRailView()
const { t } = useI18n()
const { width, collapsed: isCollapsed, dragging, grip, toggleCollapsed } = useRailWidth()
// Wider with larger text, never narrower than it was dragged to.
const shownWidth = computed(() => {
  const px = isCollapsed.value ? COLLAPSED_RAIL_WIDTH : width.value
  return { width: `${px}px`, minWidth: `${px / 16}rem` }
})
const waiting = useWaiting()
const inStudio = computed(() => appMode.value === "studio")
// Studio hides the session on the screen, and its questions with it.
const calls = computed(() => (inStudio.value ? waiting.all : waiting.elsewhere).value)
const held = computed(() => calls.value.some((item) => !isPatient(item)))
const popoverOpen = ref(false)
const newOpen = ref(false)
// Registered rail groups (package UI extensions), below the built-in groups.
const extraRailGroups = computed(() => [...railGroups.entries()].map(([id, g]) => ({ id, ...g })).sort((a, b) => a.order - b.order))
const STRIP = [
  { id: "lab", label: "lab.rail.lab", icon: "i-carbon-home", app: "terrarium", tab: { id: "dashboard" } },
  { id: "history", label: "lab.history.title", icon: "i-carbon-recently-viewed", tab: { kind: "saved-sessions", id: "saved-sessions" } },
  { id: "pearls", label: "pearl.list.title", icon: "i-carbon-paint-brush", tab: { kind: "pearls", id: "pearls" } },
  { id: "library", label: "lab.library.title", icon: "i-carbon-catalog", tab: { kind: "catalog", id: "catalog" } },
  { id: "studio", label: "lab.rail.studio", icon: "i-carbon-tool-box", app: "studio", tab: { id: "dashboard" } },
]

function stripActive(item) {
  if (item.app) return item.app === appMode.value && (item.app === "studio" || tabs.activeId === item.tab.id)
  return appMode.value !== "studio" && tabs.activeId === item.tab.id
}

/** Shell tabs live in Terrarium mode; opening one from Studio goes there. */
function openShellTab(tab) {
  if (appMode.value === "studio") setAppMode("terrarium")
  tabs.openTab(tab)
}

/** Lead to the only question, or to the list of them; the sessions are shown in Terrarium mode. */
function openWaiting() {
  if (inStudio.value) setAppMode("terrarium")
  if (calls.value.length === 1) waiting.show(calls.value[0])
  else tabs.openTab({ kind: "waiting", id: "waiting" })
}

function onStripNew() {
  if (appMode.value === "studio") goStudio({ view: "new" })
  else newOpen.value = true
}

function togglePopover() {
  popoverOpen.value = !popoverOpen.value
}

function openPalette() {
  // Palette store exposes openPalette / closePalette / toggle.
  if (typeof palette.openPalette === "function") palette.openPalette()
  else if (typeof palette.toggle === "function") palette.toggle()
}

function openHostPicker() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("kt-open-host-picker"))
  }
}

function cycleLocale() {
  if (typeof locale.cycle === "function") locale.cycle()
  else if (typeof locale.toggle === "function") locale.toggle()
}
</script>
