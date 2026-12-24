<template>
  <div class="flex flex-col gap-2" data-test="delete-pearl-question">
    <p class="m-0 break-words">{{ t("pearl.delete.ask", { name: title || t("pearl.name") }) }}</p>
    <p class="m-0 kt-text-caption text-secondary break-words" data-test="delete-pearl-where">{{ session ? t("pearl.delete.where", { creature, session }) : t("pearl.delete.here", { creature }) }}</p>
    <p v-if="inChat" class="m-0 kt-text-caption text-secondary" data-test="delete-pearl-chat">{{ t("pearl.delete.inChat") }}</p>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** The question before a pearl is deleted: where it was made (without `session`: in the one on screen), and what stays. `inChat` is for a picture that a message shows. */
defineProps({
  title: { type: String, default: "" },
  creature: { type: String, required: true },
  session: { type: String, default: "" },
  inChat: { type: Boolean, default: false },
})
const { t } = useI18n()
</script>
