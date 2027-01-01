<template>
  <div class="kt-tap kt-v2 flex flex-col py-1" data-test="studio-rail">
    <StudioWorkspaceMenu />
    <button type="button" class="ml-3 mb-1.5 h-8 rounded-lg bg-iolite text-white hover:bg-iolite-shadow flex items-center justify-center gap-1.5 kt-text-body font-medium" data-test="studio-rail-new" data-control="creature.new" :aria-current="route.view === 'overview' ? 'page' : undefined" @click="begin"><span class="i-carbon-add-large" />{{ t("studioApp.nav.new") }}</button>
    <div :class="HEAD">
      <span class="flex-1">{{ t("studioApp.nav.creatures") }}</span>
    </div>
    <p v-if="ws.isOpen && !ws.creatures.length" :class="EMPTY">{{ t("studioApp.nav.noCreatures") }}</p>
    <div v-for="c in ws.creatures" :key="c.path" class="st-rail-row" :class="{ 'is-open': isOpen('creature', folderOf(c)) }" @contextmenu="open($event, creatureThing(c))">
      <button type="button" v-bind="itemLook(isOpen('creature', folderOf(c)))" :title="c.name" :data-test="`studio-rail-creature-${c.name}`" @click="goStudio({ view: 'creature', name: folderOf(c) })">
        <LookFace :id="faces[folderOf(c)]" :size="20" class="-ml-0.5 shrink-0"><span :class="CREATURE_ICON" class="shrink-0 text-iolite" /></LookFace><span class="truncate">{{ c.name }}</span>
        <SideMark :mark="marks.creatures[folderOf(c)]" class="shrink-0" />
      </button>
      <MoreButton v-if="has" :name="c.name" class="st-rail-more" :data-test="`studio-rail-more-${c.name}`" @click="open($event, creatureThing(c))" />
    </div>

    <template v-if="terrariums.length">
      <div :class="HEAD">
        <span class="flex-1">{{ t("raise.start.teams") }}</span>
      </div>
      <div v-for="tr in terrariums" :key="tr.path || tr.name" class="st-rail-row" :class="{ 'is-open': isOpen('team', teamFolderOf(tr)) }" @contextmenu="open($event, teamThing(tr))">
        <button type="button" v-bind="itemLook(isOpen('team', teamFolderOf(tr)))" :title="tr.name" :data-test="`studio-rail-terrarium-${tr.name}`" @click="goStudio({ view: 'team', name: teamFolderOf(tr) })">
          <span :class="TERRARIUM_ICON" class="shrink-0 text-taaffeite" /><span class="truncate">{{ tr.name }}</span>
          <SideMark :mark="marks.teams[teamFolderOf(tr)]" class="shrink-0" />
        </button>
        <MoreButton v-if="has" :name="tr.name" class="st-rail-more" :data-test="`studio-rail-more-${tr.name}`" @click="open($event, teamThing(tr))" />
      </div>
    </template>

    <div :class="HEAD" class="[@media(pointer:coarse)]:!pr-4 [@media(pointer:coarse)]:!mt-5">
      <span class="flex-1">{{ t("raise.start.parts") }}</span>
      <button type="button" class="-mr-0.5 i-carbon-add w-4 h-4 hover:text-iolite" :title="t('raise.start.byItself')" :aria-label="t('raise.start.byItself')" data-test="studio-rail-new-module" @click="goStudio({ view: 'new' })" />
    </div>
    <p v-if="ws.isOpen && !modules.length" :class="EMPTY">{{ t("raise.start.noParts") }}</p>
    <template v-for="group in groups" :key="group.kind">
      <div class="px-3 pt-1.5 pb-0.5 flex items-center gap-1.5 kt-text-caption text-warm-500"><span :class="[group.icon, group.accent]" />{{ t(`studioApp.kind.${group.kind}.noun`) }}</div>
      <div v-for="m in group.items" :key="m.name" class="st-rail-row" :class="{ 'is-open': isOpen('module', m.name, m.kind) }" @contextmenu="open($event, partThing(m))">
        <button type="button" v-bind="itemLook(isOpen('module', m.name, m.kind))" class="!pl-7" :title="m.name" :data-test="`studio-rail-module-${m.kind}-${m.name}`" @click="goStudio({ view: 'module', kind: m.kind, name: m.name })">
          <span class="truncate">{{ m.name }}</span>
          <span v-if="m.users && !m.users.length" class="ml-auto w-1.5 h-1.5 rounded-full bg-amber shrink-0" :title="t('studioApp.overview.unused')" />
        </button>
        <MoreButton v-if="has" :name="m.name" class="st-rail-more" :data-test="`studio-rail-more-${m.name}`" @click="open($event, partThing(m))" />
      </div>
    </template>
    <ThingMenu :menu="menu" @close="menu = null" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import StudioWorkspaceMenu from "@/features/studio/app/rail/StudioWorkspaceMenu.vue"
import { CREATURE_ICON, MODULE_KINDS, TERRARIUM_ICON, folderOf, teamFolderOf, workspaceModules } from "@/features/studio/app/studioKinds"
import MoreButton from "@/features/studio/deleting/MoreButton.vue"
import ThingMenu from "@/features/studio/deleting/ThingMenu.vue"
import { creatureThing, partThing, teamThing, useThingMenu } from "@/features/studio/deleting/useThingMenu"
import { goStudio, useStudioRoute } from "@/state/tabs/useStudioRoute"
import LookFace from "@/features/looks/figure/LookFace.vue"
import SideMark from "@/features/studio/design/frame/SideMark.vue"
import { useFaces } from "@/features/studio/raise/useFaces"
import { useMarks } from "@/features/studio/raise/useMarks"
import { askForSentence } from "@/features/studio/start/sentence"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"

/** The rail in Studio mode: the workspace, New, which is the start page, and every creature, team and own part of the workspace with its menu. */
const HEAD = "mt-3 px-3 pb-1 flex items-center gap-1 kt-text-micro text-warm-500"
const EMPTY = "px-3 py-1 kt-text-caption text-warm-400"

const { t } = useI18n()
const ws = useStudioWorkspaceStore()
const { route } = useStudioRoute()
const marks = useMarks()
const faces = useFaces()
const { menu, has, open } = useThingMenu()

const isOpen = (view, name, kind) => route.value.view === view && route.value.name === name && (!kind || route.value.kind === kind)

const modules = computed(() => workspaceModules(ws.summary))
const terrariums = computed(() => ws.summary?.terrariums || [])
const groups = computed(() => MODULE_KINDS.map((k) => ({ ...k, items: modules.value.filter((m) => m.kind === k.kind) })).filter((g) => g.items.length))

function begin() {
  goStudio({ view: "overview" })
  askForSentence()
}

function itemLook(active) {
  return {
    class: ["w-full flex items-center gap-2 px-3 py-1.5 kt-text-body text-left transition-colors min-w-0", active ? "text-warm-800 dark:text-warm-200 bg-warm-300/50 dark:bg-warm-700/50 font-medium" : "text-warm-600 dark:text-warm-400 hover:bg-warm-300/50 dark:hover:bg-warm-700/50 hover:text-warm-800 dark:hover:text-warm-200"],
    "aria-current": active ? "page" : undefined,
  }
}
</script>

<style scoped>
.st-rail-row {
  position: relative;
}
.st-rail-more {
  position: absolute;
  top: 50%;
  right: 0.25rem;
  width: 1.5rem;
  height: 1.5rem;
  transform: translateY(-50%);
  opacity: 0;
}
.st-rail-row:is(:hover, :focus-within, .is-open) .st-rail-more {
  opacity: 1;
}
.st-rail-row:is(:hover, :focus-within, .is-open) > button:first-child {
  padding-right: 2rem;
}
@media (pointer: coarse) {
  .st-rail-more {
    top: 0;
    right: 0;
    width: 2.75rem;
    height: 100%;
    min-height: 0;
    transform: none;
    opacity: 1;
  }
  .st-rail-row > button:first-child {
    padding-right: 2.75rem;
  }
}
</style>
