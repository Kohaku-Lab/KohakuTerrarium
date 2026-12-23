<template>
  <SetupScreen v-if="unfinished(setup.view)" class="m-auto px-4 py-6" />
  <div v-else-if="ready" class="m-auto flex flex-col items-center">
    <LabEmptyHero :starts="starts" @new="$emit('new', $event)" />
    <button v-if="offers" type="button" class="mt-3 min-h-11 sm:min-h-8 px-2 bg-transparent border-none text-[13px] text-iolite dark:text-iolite-light hover:underline" data-test="lab-setup" @click="openSettingsSection('setup')">{{ t("setup.connect") }}</button>
  </div>
</template>

<script setup>
import { computed, watch } from "vue"

import LabEmptyHero from "@/components/lab/shared/LabEmptyHero.vue"
import { loadSetup, setup, unfinished, wasFine } from "@/components/setup/state"
import { followBrowserLanguage } from "@/components/setup/browserLanguage"
import { useHostsStore } from "@/stores/hosts"
import { openSettingsSection } from "@/stores/settingsNav"
import { useI18n } from "@/utils/i18n"
import { lazyView } from "@/utils/lazyView"

const SetupScreen = lazyView(() => import("@/components/setup/screen/SetupScreen.vue"), { prefetch: false })

/** The lab with nothing running: setup until this host is ready, then the start button and the quick starts. */
defineProps({ starts: { type: Array, default: () => [] } })
defineEmits(["new"])

const { t } = useI18n()
const fine = wasFine()
const ready = computed(() => setup.view || setup.failed || fine)
const offers = computed(() => setup.view?.audience === "owner" && !setup.view.connected)

/** The first run speaks the language of the browser, unless one was chosen here. */
async function ask() {
  await loadSetup()
  if (unfinished(setup.view) && (await followBrowserLanguage())) await loadSetup()
}
watch(
  () => useHostsStore().activeHostId,
  (_, before) => {
    if (before !== undefined) setup.view = null
    void ask()
  },
  { immediate: true },
)
</script>
