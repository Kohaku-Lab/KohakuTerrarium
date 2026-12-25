<template>
  <NoteRow v-if="cannotStartAtLogin(state)">
    <span class="text-warm-600 dark:text-warm-300">{{ t("cluster.login.header") }}</span> · {{ t("cluster.login.linux") }}
  </NoteRow>
</template>

<script setup>
import NoteRow from "@/features/settings/lab/machines/NoteRow.vue"
import { cannotStartAtLogin } from "@/features/settings/lab/startAtLogin"
import { useI18n } from "@/platform/i18n/i18n"

/** Says under the row of a machine why it cannot start at login; nothing for one that can. */
defineProps({
  state: { type: Object, default: undefined },
})
const { t } = useI18n()
</script>
