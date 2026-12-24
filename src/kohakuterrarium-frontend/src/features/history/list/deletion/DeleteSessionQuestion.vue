<template>
  <div class="flex flex-col gap-2" data-test="delete-session-question">
    <p class="m-0 break-words">{{ t("sessions.deleteConfirm", { name: label }) }}</p>
    <p v-if="unsaved" class="m-0 break-words" data-test="delete-unsaved">{{ t("sessionDelete.unsaved", { titles: unsaved }) }}</p>
    <template v-if="about">
      <p v-if="about.files && about.shown_elsewhere" class="m-0 kt-text-caption text-secondary" data-test="delete-files-shared">{{ t("sessionDelete.shared") }}</p>
      <div v-if="offers.length" class="flex flex-col gap-0.5">
        <label class="inline-flex items-start gap-2 cursor-pointer select-none" data-test="delete-files">
          <input type="checkbox" class="mt-1 shrink-0 w-3.5 h-3.5 rounded border-warm-300 dark:border-warm-600 accent-iolite cursor-pointer" @change="$emit('artifacts', $event.target.checked)" />
          <span class="flex flex-col"
            ><span v-for="offer in offers" :key="offer">{{ offer }}</span></span
          >
        </label>
        <p class="m-0 pl-5.5 kt-text-caption text-secondary">{{ t("sessionDelete.filesStay") }}</p>
      </div>
      <p v-if="about.pearls" class="m-0 kt-text-caption text-secondary" data-test="delete-pearls">{{ t("sessionDelete.pearls", { n: about.pearls }) }}</p>
      <p v-if="about.node" class="m-0 kt-text-caption text-secondary" data-test="delete-machine">{{ machines }}</p>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { sessionAPI } from "@/platform/api/api"
import { textTitles } from "@/features/canvas/waiting/waitingTexts"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { machineName } from "@/features/cluster/machineName"
import { useI18n } from "@/platform/i18n/i18n"

/** The question before a session is deleted: what goes, what stays, and `artifacts` tells whether its files go too. */
const props = defineProps({ name: { type: String, required: true }, label: { type: String, required: true } })
defineEmits(["artifacts"])
const { t } = useI18n()
const about = ref(null)
const unsaved = textTitles(props.name, { all: true })
const files = computed(() => (about.value?.shown_elsewhere ? 0 : about.value?.files))
/** What the box deletes: its files, the desktops of its creatures, what a machine that is away may have. */
const offers = computed(() => {
  const { bytes, desks, node, node_away: away, shown_elsewhere: shown } = about.value
  const lines = []
  if (files.value) {
    const key = desks ? "sessionDelete.filesAndDesks" : "sessionDelete.files"
    lines.push(t(key, { n: files.value, size: formatBytes(bytes), desks }))
  } else if (desks) lines.push(t("sessionDelete.desks", { n: desks }))
  if (away && !shown && !files.value) lines.push(t("sessionDelete.filesAway", { machine: node }))
  return lines
})
/** Which copies on machines go now, and which once their machine is back. */
const machines = computed(() => {
  const { node, node_away: away, nodes_now: now } = about.value
  const line = t(away ? "sessionDelete.machineAway" : "sessionDelete.machine", { machine: node })
  if (!now?.length) return line
  const names = now.map((one) => machineName(one, t))
  return `${t("sessionDelete.machineNow", { machines: names.join(", ") })} ${line}`
})

onMounted(async () => {
  try {
    about.value = await sessionAPI.describeDeletion(props.name)
  } catch {
    // Without an answer only the session is deleted.
  }
})
</script>
