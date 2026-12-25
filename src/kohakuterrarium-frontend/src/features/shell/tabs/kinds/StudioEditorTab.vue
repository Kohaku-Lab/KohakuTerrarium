<template>
  <div class="h-full overflow-hidden">
    <!-- workspace picker (Studio "home") — entityKind === "home" -->
    <StudioHomePage v-if="kind === 'home'" />

    <!-- workspace dashboard — entityKind === "workspace" -->
    <StudioWorkspacePage v-else-if="kind === 'workspace'" :key="tab.workspace" :workspace-path-prop="tab.workspace" />

    <!-- creature editor — entityKind === "creature" -->
    <StudioCreaturePage v-else-if="kind === 'creature'" :creature-name-prop="tab.entity" />

    <!-- module editor — entityKind === "module" — moduleKind in tab.module_kind -->
    <StudioModulePage v-else-if="kind === 'module'" :module-kind-prop="tab.module_kind || tab.entityKind" :module-name-prop="tab.entity" />

    <div v-else class="p-8 text-center text-warm-500 kt-text-body">
      {{ t("studio.unknownKind", { kind }) }}
    </div>
  </div>
</template>

<script setup>
import { computed, provide } from "vue"

import { goStudio } from "@/features/studio/app/useStudioRoute"
import StudioHomePage from "@/features/studio/pages/StudioHomePage.vue"
import StudioWorkspacePage from "@/features/studio/pages/StudioWorkspacePage.vue"
import StudioCreaturePage from "@/features/studio/pages/StudioCreaturePage.vue"
import StudioModulePage from "@/features/studio/pages/StudioModulePage.vue"
import { STUDIO_NAV_INJECT_KEY } from "@/features/studio/store/useStudioNav"
import { useTabsStore } from "@/state/tabs/tabs"
import { setAppMode } from "@/state/tabs/useAppMode"
import { useI18n } from "@/platform/i18n/i18n"
import { buildStudioTabId } from "@/state/tabs/tabsUrl"

/**
 * A Studio page in a shell tab — the workspace picker, a workspace, a
 * creature or a module, by `tab.entityKind` — for Studio tabs a browser
 * still holds; Studio itself is the app the rail switches to.
 */
const props = defineProps({
  tab: { type: Object, required: true },
})

const tabs = useTabsStore()
const { t } = useI18n()

const kind = computed(() => props.tab.entityKind || "home")

// One page opens another as a tab; the ids are stable, so what is open already comes to the front.
provide(STUDIO_NAV_INJECT_KEY, {
  openHome() {
    tabs.openTab({
      kind: "studio-editor",
      id: buildStudioTabId({ entityKind: "home" }),
      workspace: "",
      entity: "home",
      entityKind: "home",
    })
  },
  openWorkspace(rootPath) {
    tabs.openTab({
      kind: "studio-editor",
      id: buildStudioTabId({ entityKind: "workspace", workspace: rootPath }),
      workspace: rootPath,
      entity: rootPath,
      entityKind: "workspace",
    })
  },
  openCreature(name, opts = {}) {
    const ws = opts.workspace || ""
    tabs.openTab({
      kind: "studio-editor",
      id: buildStudioTabId({ entityKind: "creature", workspace: ws, entity: name }),
      workspace: ws,
      entity: name,
      entityKind: "creature",
    })
  },
  // Teams are only in Studio itself.
  openTeam(name, { member = "" } = {}) {
    goStudio({ view: "team", name, member })
    setAppMode("studio")
  },
  goOnAsCreature(name) {
    this.openCreature(name)
  },
  openModule(moduleKind, name, opts = {}) {
    const ws = opts.workspace || ""
    tabs.openTab({
      kind: "studio-editor",
      id: buildStudioTabId({ entityKind: "module", workspace: ws, entity: name, moduleKind }),
      workspace: ws,
      entity: name,
      entityKind: "module",
      module_kind: moduleKind,
    })
  },
})
</script>
