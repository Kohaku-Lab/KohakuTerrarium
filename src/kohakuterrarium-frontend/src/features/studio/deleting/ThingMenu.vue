<template>
  <GraphContextMenu v-if="menu" :x="menu.x" :y="menu.y" :flip-y="menu.flipY" :align="menu.align" :title="menu.thing.title" :items="items" data-test="thing-menu" @pick="pick" @close="$emit('close')" />
</template>

<script setup>
import { computed } from "vue"

import GraphContextMenu from "@/design/menu/GraphContextMenu.vue"
import { isInstalled } from "@/features/studio/app/ownProject"
import { deleteThing } from "@/features/studio/deleting/deleteThing"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"
import { setAppMode } from "@/state/tabs/useAppMode"
import { useTabsStore } from "@/state/tabs/tabs"
import "@/platform/i18n/deletionTexts"

/** What can be done with a creature, a team or a part of the open folder. One that an installed package brought is the package's: the menu leads there. */
const props = defineProps({
  /** That of `useThingMenu`. */
  menu: { type: Object, default: null },
})
const emit = defineEmits(["close", "deleted"])

const { t } = useI18n()
const ws = useStudioWorkspaceStore()

const items = computed(() => {
  if (isInstalled(ws)) return [{ id: "package", label: t("studioDelete.ofPackage", { name: ws.summary.package.name }), icon: "i-carbon-box" }]
  return [{ id: "delete", label: t("common.delete"), icon: "i-carbon-trash-can", danger: true }]
})

async function pick(id) {
  const { thing } = props.menu
  emit("close")
  if (id === "delete") {
    if (await deleteThing(t, thing)) emit("deleted", thing)
    return
  }
  setAppMode("terrarium")
  useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "installed" })
}
</script>
