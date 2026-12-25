<template>
  <div class="kt-tap kt-v2 kt-v2-canvas h-full min-w-0 flex-1 flex flex-col overflow-hidden" :class="UNFRAMED.includes(route.view) && 'pb-[env(safe-area-inset-bottom)]'" data-test="studio-app">
    <div v-if="!ws.isOpen" class="flex-1 flex flex-col items-center justify-center gap-3 kt-text-caption text-warm-500" data-test="studio-opening">
      <template v-if="failed">
        <span class="i-carbon-warning text-2xl text-coral" />
        <p class="text-coral max-w-md text-center">{{ failed }}</p>
        <button type="button" class="h-8 px-3 rounded-lg kt-text-body bg-iolite text-white hover:bg-iolite-shadow" data-test="studio-retry" @click="start">{{ t("studioApp.ws.project") }}</button>
      </template>
      <template v-else>
        <span class="i-carbon-circle-dash animate-spin kt-text-h2" />
        {{ t("studioApp.ws.opening") }}
      </template>
    </div>
    <StudioStart v-else-if="route.view === 'overview'" />
    <StudioCreaturePage v-else-if="route.view === 'creature' || route.view === 'team'" :key="pageOf(route)" :creature-name-prop="route.view === 'creature' ? route.name : ''" :team="route.view === 'team' ? route.name : ''" :member="route.member || ''" />
    <StudioModulePage v-else-if="route.view === 'module'" :key="`m:${route.kind}:${route.name}`" :module-kind-prop="route.kind" :module-name-prop="route.name" />
    <StudioCreate v-else-if="route.view === 'new'" :key="`n:${route.kind || ''}:${route.mode || ''}:${route.into || ''}`" :kind="route.kind || null" :starter="route.starter || null" :mode="route.mode || 'starter'" :into="route.into || ''" />
  </div>
</template>

<script setup>
import { onMounted, provide, ref } from "vue"

import StudioCreate from "@/features/studio/app/create/StudioCreate.vue"
import StudioStart from "@/features/studio/start/StudioStart.vue"
import { goOnStudio, goStudio, pageOf, useStudioRoute } from "@/features/studio/app/useStudioRoute"
import { useStudioWorkspace } from "@/features/studio/app/useStudioWorkspace"
import StudioCreaturePage from "@/features/studio/pages/StudioCreaturePage.vue"
import StudioModulePage from "@/features/studio/pages/StudioModulePage.vue"
import { STUDIO_NAV_INJECT_KEY } from "@/features/studio/store/useStudioNav"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"

/**
 * Studio as an app: the whole main area, no shell tabs. It opens the
 * remembered workspace (the local project by default) and shows the
 * overview, an editor, or a create flow; the rail navigator moves it.
 */
const { t } = useI18n()
const { route } = useStudioRoute()
const { ws, openWorkspace, ensureWorkspace } = useStudioWorkspace()
/** What is open and does not itself keep clear of the bar at the bottom of a phone. */
const UNFRAMED = ["new", "module"]
const failed = ref("")

provide(STUDIO_NAV_INJECT_KEY, {
  openHome: () => goStudio({ view: "overview" }),
  openWorkspace(root) {
    if (root && root !== ws.root) openWorkspace(root).catch(() => {})
    else goStudio({ view: "overview" })
  },
  openCreature: (name) => goStudio({ view: "creature", name }),
  /** A team, or a `member` of it; `goesOn` when the open page has become it. */
  openTeam: (name, { member = "", goesOn = false } = {}) => (goesOn ? goOnStudio : goStudio)({ view: "team", name, member }),
  goOnAsCreature: (name) => goOnStudio({ view: "creature", name }),
  openModule: (kind, name) => goStudio({ view: "module", kind, name }),
})

async function start() {
  failed.value = ""
  try {
    await ensureWorkspace()
  } catch (err) {
    failed.value = err?.message || String(err)
  }
}

onMounted(start)
</script>
