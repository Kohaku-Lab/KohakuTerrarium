<template>
  <GraphContextMenu v-if="menu" :x="menu.x" :y="menu.y" :flip-y="menu.flipY" :align="menu.align" :title="menu.thing.title" :items="items" data-test="thing-menu" @pick="pick" @close="$emit('close')" />
  <NewSessionDialog v-if="starting" :mode="starting.kind === 'teams' ? 'terrarium' : 'creature'" :initial-config="starting.config" @started="(started) => started.opened && setAppMode('terrarium')" @close="starting = null" />
</template>

<script setup>
import { computed, shallowRef } from "vue"
import { ElMessage } from "element-plus"

import GraphContextMenu from "@/design/menu/GraphContextMenu.vue"
import { copyTexts } from "@/features/catalog/packageCopy"
import { NewSessionDialog } from "@/features/newSession/lazyDialog"
import { isInstalled } from "@/features/studio/app/ownProject"
import { deleteThing } from "@/features/studio/deleting/deleteThing"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { copyThing, openThing, renameThing } from "@/features/studio/thing/thingActions"
import { useCopy } from "@/platform/clipboard/useCopy"
import { useI18n } from "@/platform/i18n/i18n"
import { setAppMode } from "@/state/tabs/useAppMode"
import { useTabsStore } from "@/state/tabs/tabs"
import "@/platform/i18n/deletionTexts"
import "@/platform/i18n/studioTexts"

/** What can be done with a creature, a team or a part of the open folder. One that an installed package brought is the package's: in place of deleting it the menu leads there. */
const props = defineProps({
  /** That of `useThingMenu`. */
  menu: { type: Object, default: null },
  /** Whether it is the menu of the page on which the thing is open, which starts a conversation with a button. */
  here: { type: Boolean, default: false },
})
const emit = defineEmits(["close", "deleted", "renamed"])

const { t } = useI18n()
const { copy } = useCopy()
const ws = useStudioWorkspaceStore()
/** What the New session dialog is open for. */
const starting = shallowRef(null)

const items = computed(() => {
  const { kind, config, path } = props.menu.thing
  const ofPackage = isInstalled(ws)
  const mayChange = !ofPackage && ws.summary?.writable !== false
  const copyText = ws.summary?.is_project ? "studioApp.menu.copy" : copyTexts(ws.summary?.package).button
  return [!props.here && { id: "open", label: t("studioApp.menu.open"), icon: "i-carbon-launch" }, !props.here && config && { id: "start", label: t("studioApp.run.label"), icon: "i-carbon-chat-launch" }, kind !== "teams" && { id: "copy", label: t(copyText), icon: "i-carbon-copy" }, mayChange && config && { id: "rename", label: t("lab.history.rename"), icon: "i-carbon-edit" }, path && { id: "path", label: t("studioApp.away.copyPath"), icon: "i-carbon-folder" }, (mayChange || ofPackage) && { id: "line", divider: true }, ofPackage && { id: "package", label: t("studioDelete.ofPackage", { name: ws.summary.package.name }), icon: "i-carbon-box" }, mayChange && { id: "delete", label: t("common.delete"), icon: "i-carbon-trash-can", danger: true }].filter(Boolean)
})

const ACTIONS = {
  open: openThing,
  start: (thing) => (starting.value = thing),
  copy: (thing) => copyThing(t, thing),
  rename: async (thing) => (await renameThing(t, thing)) && emit("renamed", thing),
  path: copyPath,
  package: openLibrary,
  delete: async (thing) => (await deleteThing(t, thing)) && emit("deleted", thing),
}

function pick(id) {
  const { thing } = props.menu
  emit("close")
  void ACTIONS[id](thing)
}

async function copyPath({ path }) {
  // That of a part is told from the open folder on.
  const whole = /^([a-z]:)?[\\/]/i.test(path) ? path : `${ws.root}/${path}`
  if (await copy(whole)) ElMessage.success(t("studioApp.overview.copied", { ref: whole }))
}

function openLibrary() {
  setAppMode("terrarium")
  useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "installed" })
}
</script>
