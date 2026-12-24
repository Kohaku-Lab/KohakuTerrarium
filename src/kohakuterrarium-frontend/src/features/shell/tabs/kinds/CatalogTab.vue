<template>
  <CatalogPanel :initial-tab="tab.view || (tab.kind === 'extensions' ? 'modules' : readLocalPref(LAST_VIEW)) || 'browse'" :initial-machine="tab.machine || ''" :tab-request="tab.viewRequest || 0" @view="keep" />
</template>

<script setup>
// The Library tab: marketplace, installed packages and the modules they contribute.
// It opens on the list that was shown last; an `extensions` tab (from an older layout)
// opens it on the modules list.
import CatalogPanel from "@/features/catalog/CatalogTab.vue"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const LAST_VIEW = "kt.library.view"

const props = defineProps({ tab: { type: Object, required: true } })
const tabs = useTabsStore()

function keep(view) {
  writeLocalPref(LAST_VIEW, view)
  tabs.setLibraryView(props.tab.id, view)
}
</script>
