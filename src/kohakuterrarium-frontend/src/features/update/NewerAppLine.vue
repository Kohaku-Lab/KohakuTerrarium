<template>
  <div v-if="shown" class="kt-v2-card !rounded-lg shrink-0 w-full pl-3 pr-1.5 py-1.5 flex flex-wrap items-center gap-x-2 kt-text-body text-warm-700 dark:text-warm-200" role="status" data-test="newer-app">
    <span class="flex-1 min-w-0 max-sm:basis-full max-sm:py-1.5 [overflow-wrap:anywhere]"
      >{{ text }}<span v-if="why" class="block kt-text-caption text-coral" data-test="newer-app-why">{{ t("update.app.why", { reason: why }) }}</span></span
    >
    <button type="button" class="min-h-11 sm:min-h-7 px-3 rounded-md border-none font-medium bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-60" :disabled="newer.installing" data-test="newer-app-act" @click="act"><span v-if="newer.installing" class="i-carbon-renew animate-spin inline-block align-[-2px] mr-1" />{{ t(label) }}</button>
    <button v-if="!inSettings" type="button" class="min-h-11 sm:min-h-7 px-2 rounded-md border-none bg-transparent text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" data-test="newer-app-later" @click="later">{{ t("update.later") }}</button>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import { RELEASES_URL, useNewerAppStore } from "@/features/update/newerApp"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { openExternal } from "@/platform/links/openLinks"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import { useTabsStore } from "@/state/tabs/tabs"

/**
 * One line for whoever looks after this KT: a newer release is out, else the desktop app itself
 * has changed since the one here. Put off, it stays away until there is something else to tell.
 */
const props = defineProps({ inSettings: { type: Boolean, default: false } })

const PUT_OFF = "kt.newerApp.putOff"

const { t } = useI18n()
const auth = useAuthStore()
const newer = useNewerAppStore()
const putOff = ref(readLocalPref(PUT_OFF) || "")

// The settings say above this line which release is out.
const release = computed(() => (props.inSettings ? "" : newer.release))
const told = computed(() => {
  if (release.value) return `release ${release.value}`
  return newer.older ? `app ${newer.older.changed}` : ""
})
const shown = computed(() => auth.mayChangeHost && told.value && (props.inSettings || told.value !== putOff.value))
const text = computed(() => (release.value ? t("update.app.release", { version: release.value }) : t("update.app.older", { own: newer.older.own, release: newer.older.release })))
const why = computed(() => (release.value ? "" : newer.older.why))
const label = computed(() => {
  if (release.value) return "update.app.see"
  return newer.older.installs ? "update.app.install" : "update.app.download"
})

async function act() {
  if (release.value) return useTabsStore().openTab({ kind: "settings", id: "settings", section: "software" })
  if (!newer.older.installs) return openExternal(RELEASES_URL)
  const { done, error } = await newer.install()
  if (done) return
  ElMessage.error([t("update.app.failed"), error && t("update.app.why", { reason: error })].filter(Boolean).join(" "))
  newer.older.installs = false
}

function later() {
  putOff.value = told.value
  writeLocalPref(PUT_OFF, putOff.value)
}

useServerChanged(["settings"], () => newer.load())
onMounted(() => props.inSettings || newer.load())
</script>
