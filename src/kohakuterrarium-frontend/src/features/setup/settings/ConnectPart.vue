<template>
  <div class="flex flex-col gap-6" data-test="connect-part">
    <button v-if="!isCompact" type="button" class="kt-tap-around self-start flex items-center gap-1 bg-transparent border-none kt-text-body text-iolite" data-test="setup-section-back" @click="leave"><span class="i-carbon-chevron-left" />{{ t("common.back") }}</button>
    <p v-if="!setup.view" class="m-0 kt-text-body" :class="setup.failed ? 'text-[var(--kg-ink-coral)]' : 'text-warm-500'">{{ t(setup.failed ? "setup.unreachable" : "common.loading") }}</p>
    <SetupScreen v-else ref="screen" again class="!mx-0" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from "vue"

import { useInnerPage } from "@/features/settings/layout/innerPage"
import SetupScreen from "@/features/setup/screen/SetupScreen.vue"
import { backToBefore, leaveConnecting, loadSetup, setup } from "@/features/setup/state"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The ways to connect a model, in place of the providers while `connecting`. */
const { t } = useI18n()
const { isCompact } = useDensity()
const screen = ref(null)
const trying = computed(() => Boolean(screen.value?.trying))
const leave = () => (trying.value ? screen.value.back() : backToBefore() || leaveConnecting())

useInnerPage({ back: leave, isOpen: isCompact, levels: () => (trying.value ? 2 : 1) })
onBeforeUnmount(leaveConnecting)
loadSetup()
</script>
