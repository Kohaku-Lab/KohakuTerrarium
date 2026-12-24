<template>
  <div v-if="shown" class="kt-v2-card !rounded-lg shrink-0 w-full pl-3 pr-1.5 py-1.5 flex flex-wrap items-center gap-x-2 kt-text-body text-warm-700 dark:text-warm-200" role="status" data-test="newer-packages">
    <button type="button" class="flex-1 min-w-0 max-sm:basis-full max-sm:py-1.5 border-none bg-transparent p-0 text-left text-inherit [overflow-wrap:anywhere] hover:underline" data-test="newer-packages-names" @click="openLibrary">{{ t("library.newer", { names }) }}</button>
    <button type="button" class="min-h-11 sm:min-h-7 px-3 rounded-md border-none font-medium bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-60" :disabled="newer.updating" data-test="newer-packages-update" @click="newer.update(t)"><span v-if="newer.updating" class="i-carbon-renew animate-spin inline-block align-[-2px] mr-1" />{{ t("library.updateAll") }}</button>
    <button type="button" class="min-h-11 sm:min-h-7 px-2 rounded-md border-none bg-transparent text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" data-test="newer-packages-later" @click="later">{{ t("setup.later") }}</button>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { useNewerPackagesStore } from "@/features/catalog/newer/newerPackages"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useAuthStore } from "@/platform/hosts/auth"
import { listText } from "@/platform/i18n/listText"
import { useI18n } from "@/platform/i18n/i18n"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * One line for whoever looks after this KT: which packages have a newer version, and the press
 * that updates them all. Put off, it stays away until something else is newer.
 */
const NAMES = 3
const PUT_OFF = "kt.newerPackages.putOff"

const { t, locale } = useI18n()
const auth = useAuthStore()
const newer = useNewerPackagesStore()
const putOff = ref(readLocalPref(PUT_OFF) || "")

const told = computed(() => newer.packages.map(({ name, version }) => `${name} ${version}`.trim()))
const shown = computed(() => auth.mayChangeHost && told.value.length > 0 && told.value.join() !== putOff.value)
const names = computed(() => {
  const more = told.value.length - NAMES
  const some = more > 0 ? [...told.value.slice(0, NAMES), t("library.newer.more", { n: more })] : told.value
  return listText(some, locale.value)
})

function later() {
  putOff.value = told.value.join()
  writeLocalPref(PUT_OFF, putOff.value)
}

const openLibrary = () => useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "installed" })

useServerChanged(["packages"], () => newer.load())
onMounted(() => newer.load())
</script>
