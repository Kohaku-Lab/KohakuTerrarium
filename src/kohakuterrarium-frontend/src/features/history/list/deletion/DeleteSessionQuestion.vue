<template>
  <div class="flex flex-col gap-2" data-test="delete-session-question">
    <p class="m-0 break-words">{{ t("sessions.deleteConfirm", { name: label }) }}</p>
    <template v-if="about">
      <p v-if="about.files && about.shown_elsewhere" class="m-0 text-xs text-secondary" data-test="delete-files-shared">{{ t("sessionDelete.shared") }}</p>
      <div v-if="files || about.desks" class="flex flex-col gap-0.5">
        <label class="inline-flex items-start gap-2 cursor-pointer select-none" data-test="delete-files">
          <input type="checkbox" class="mt-1 shrink-0 w-3.5 h-3.5 rounded border-warm-300 dark:border-warm-600 accent-iolite cursor-pointer" @change="$emit('artifacts', $event.target.checked)" />
          <span>{{ offer }}</span>
        </label>
        <p class="m-0 pl-5.5 text-xs text-secondary">{{ t("sessionDelete.filesStay") }}</p>
      </div>
      <p v-if="about.pearls" class="m-0 text-xs text-secondary" data-test="delete-pearls">{{ t("sessionDelete.pearls") }}</p>
      <p v-if="about.node" class="m-0 text-xs text-secondary" data-test="delete-machine">{{ t(about.node_away ? "sessionDelete.machineAway" : "sessionDelete.machine", { machine: about.node }) }}</p>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { sessionAPI } from "@/platform/api/api"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { useI18n } from "@/platform/i18n/i18n"

/** The question before a session is deleted: what goes, what stays, and `artifacts` tells whether its files go too. */
const props = defineProps({ name: { type: String, required: true }, label: { type: String, required: true } })
defineEmits(["artifacts"])
const { t } = useI18n()
const about = ref(null)
const files = computed(() => (about.value?.shown_elsewhere ? 0 : about.value?.files))
/** What the box deletes: its files, the desktops of its creatures, or both. */
const offer = computed(() => {
  const { bytes, desks } = about.value
  if (!files.value) return t("sessionDelete.desks", { n: desks })
  const key = desks ? "sessionDelete.filesAndDesks" : "sessionDelete.files"
  return t(key, { n: files.value, size: formatBytes(bytes), desks })
})

onMounted(async () => {
  try {
    about.value = await sessionAPI.describeDeletion(props.name)
  } catch {
    // Without an answer only the session is deleted.
  }
})
</script>
