<template>
  <p class="m-0 kt-text-caption leading-5 text-warm-500 [overflow-wrap:anywhere]" data-test="key-place">{{ place ? t("settings.keys.storageHint", { place }) : t("settings.keys.inKeychain") }}</p>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** Where the server keeps a key that is typed here: the file `place`, or the keychain of the system when it is empty. */
defineProps({ place: { type: String, default: "" } })

const { t } = useI18n()
</script>
