<template>
  <tr v-if="cannotStartAtLogin(state)" class="border-b border-warm-100 dark:border-warm-800">
    <td colspan="5" class="px-3 pb-2 kt-text-caption text-warm-500">
      <div class="note">
        <span class="text-warm-600 dark:text-warm-300">{{ t("cluster.login.header") }}</span> · {{ t("cluster.login.linux") }}
      </div>
    </td>
  </tr>
</template>

<script setup>
import { cannotStartAtLogin } from "@/features/settings/lab/startAtLogin"
import { useI18n } from "@/platform/i18n/i18n"

/** Says under the row of a machine why it cannot start at login; nothing for one that can. */
defineProps({
  state: { type: Object, default: undefined },
})
const { t } = useI18n()
</script>

<style scoped>
/* Stays in view when the table is wider than its container and scrolls. */
.note {
  position: sticky;
  left: 0.75rem;
  width: fit-content;
  max-width: calc(100cqw - 1.5rem);
}
</style>
