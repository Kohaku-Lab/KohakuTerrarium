<template>
  <p v-if="here" class="m-0 kt-text-body text-warm-700 dark:text-warm-200" data-test="gem-on-phone">
    <span class="i-carbon-mobile text-warm-500 mr-1.5" aria-hidden="true" />{{ t("gems.stay.phone") }} <button type="button" :class="LINK" data-test="gem-to-computer" @click="toComputer">{{ t("appPlace.computer") }}</button>
  </p>
</template>

<script setup>
import { LINK } from "@/design/settings/formText"
import { onThisPhone } from "@/platform/device/phoneApp"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"

/** Where KT itself runs in the app of a phone: when a Gem wakes there, and the way to a computer. Nothing elsewhere, nor for a computer the phone shows. */
const { t } = useI18n()
const hosts = useHostsStore()
const here = hosts.isSameOrigin && onThisPhone()

const toComputer = () => {
  const page = hosts.hosts.length ? "list" : "add"
  window.dispatchEvent(new CustomEvent("kt-open-host-picker", { detail: { page } }))
}
</script>
