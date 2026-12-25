<template>
  <div class="kt-tap kt-v2 flex flex-col py-1" data-test="studio-rail">
    <StudioWorkspaceMenu />
    <button type="button" class="ml-3 mb-1.5 h-8 rounded-lg bg-iolite text-white hover:bg-iolite-shadow flex items-center justify-center gap-1.5 kt-text-body font-medium" data-test="studio-rail-new" data-control="creature.new" :aria-current="route.view === 'overview' ? 'page' : undefined" @click="begin"><span class="i-carbon-add-large" />{{ t("studioApp.nav.new") }}</button>
    <div :class="HEAD">
      <span class="flex-1">{{ t("studioApp.nav.creatures") }}</span>
    </div>
    <p v-if="ws.isOpen && !ws.creatures.length" :class="EMPTY">{{ t("studioApp.nav.noCreatures") }}</p>
    <button v-for="c in ws.creatures" :key="c.path" type="button" v-bind="itemLook(route.view === 'creature' && route.name === folderOf(c))" :title="c.name" :data-test="`studio-rail-creature-${c.name}`" @click="goStudio({ view: 'creature', name: folderOf(c) })">
      <span :class="CREATURE_ICON" class="shrink-0 text-iolite" /><span class="truncate">{{ c.name }}</span>
      <SideMark :mark="marks[folderOf(c)]" class="shrink-0" />
    </button>

    <template v-if="terrariums.length">
      <div :class="HEAD">
        <span class="flex-1">{{ t("raise.start.teams") }}</span>
      </div>
      <button v-for="tr in terrariums" :key="tr.name" type="button" v-bind="itemLook(false)" :title="t('studioApp.run.terrarium', { name: tr.name })" :data-test="`studio-rail-terrarium-${tr.name}`" @click="runRecipe = tr.ref">
        <span :class="TERRARIUM_ICON" class="shrink-0 text-taaffeite" /><span class="truncate">{{ tr.name }}</span>
        <span class="i-carbon-play ml-auto text-warm-400 shrink-0" />
      </button>
    </template>

    <div :class="HEAD" class="[@media(pointer:coarse)]:!pr-4">
      <span class="flex-1">{{ t("raise.start.parts") }}</span>
      <button type="button" class="-mr-0.5 i-carbon-add w-4 h-4 hover:text-iolite" :title="t('raise.start.byItself')" :aria-label="t('raise.start.byItself')" data-test="studio-rail-new-module" @click="goStudio({ view: 'new' })" />
    </div>
    <p v-if="ws.isOpen && !modules.length" :class="EMPTY">{{ t("raise.start.noParts") }}</p>
    <template v-for="group in groups" :key="group.kind">
      <div class="px-3 pt-1.5 pb-0.5 flex items-center gap-1.5 kt-text-caption text-warm-500"><span :class="[group.icon, group.accent]" />{{ t(`studioApp.kind.${group.kind}.noun`) }}</div>
      <button v-for="m in group.items" :key="m.name" type="button" v-bind="itemLook(route.view === 'module' && route.kind === m.kind && route.name === m.name)" class="!pl-7" :title="m.name" :data-test="`studio-rail-module-${m.kind}-${m.name}`" @click="goStudio({ view: 'module', kind: m.kind, name: m.name })">
        <span class="truncate">{{ m.name }}</span>
        <span v-if="m.users && !m.users.length" class="ml-auto w-1.5 h-1.5 rounded-full bg-amber shrink-0" :title="t('studioApp.overview.unused')" />
      </button>
    </template>
    <NewSessionDialog v-if="runRecipe" mode="terrarium" :initial-config="runRecipe" @started="(run) => run.opened && setAppMode('terrarium')" @close="runRecipe = ''" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import NewSessionDialog from "@/features/shell/newSession/NewSessionDialog.vue"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import StudioWorkspaceMenu from "@/features/studio/app/rail/StudioWorkspaceMenu.vue"
import { CREATURE_ICON, MODULE_KINDS, TERRARIUM_ICON, folderOf, workspaceModules } from "@/features/studio/app/studioKinds"
import { goStudio, useStudioRoute } from "@/features/studio/app/useStudioRoute"
import SideMark from "@/features/studio/raise/frame/SideMark.vue"
import { useMarks } from "@/features/studio/raise/useMarks"
import { askForSentence } from "@/features/studio/start/sentence"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"

/** The rail in Studio mode: the workspace, New, which is the start page, and every creature, team and own part of the workspace. */
const HEAD = "mt-3 px-3 pb-1 flex items-center gap-1 kt-text-micro uppercase tracking-wider text-warm-500"
const EMPTY = "px-3 py-1 kt-text-caption text-warm-400"

const { t } = useI18n()
const ws = useStudioWorkspaceStore()
const { route } = useStudioRoute()
const marks = useMarks()

const modules = computed(() => workspaceModules(ws.summary))
const terrariums = computed(() => ws.summary?.terrariums || [])
const runRecipe = ref("")
const groups = computed(() => MODULE_KINDS.map((k) => ({ ...k, items: modules.value.filter((m) => m.kind === k.kind) })).filter((g) => g.items.length))

function begin() {
  goStudio({ view: "overview" })
  askForSentence()
}

function itemLook(active) {
  return {
    class: ["flex items-center gap-2 px-3 py-1.5 kt-text-body text-left transition-colors min-w-0", active ? "text-warm-800 dark:text-warm-200 bg-warm-300/50 dark:bg-warm-700/50 font-medium" : "text-warm-600 dark:text-warm-400 hover:bg-warm-300/50 dark:hover:bg-warm-700/50 hover:text-warm-800 dark:hover:text-warm-200"],
    "aria-current": active ? "page" : undefined,
  }
}
</script>
