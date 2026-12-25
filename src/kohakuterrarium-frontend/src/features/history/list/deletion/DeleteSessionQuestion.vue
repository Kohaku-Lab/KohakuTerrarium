<template>
  <div class="flex flex-col gap-2" data-test="delete-session-question">
    <template v-if="many">
      <p class="m-0">{{ t("sessionDelete.several.ask", { n: sessions.length }) }}</p>
      <ul class="m-0 pl-4 kt-text-caption" data-test="delete-names">
        <li v-for="one in named" :key="one.name" class="break-words">{{ one.label }}</li>
        <li v-if="sessions.length > named.length" class="list-none text-secondary">{{ t("sessionDelete.several.more", { n: sessions.length - named.length }) }}</li>
      </ul>
      <p v-if="running" class="m-0 break-words" data-test="delete-running">{{ t("sessionDelete.several.running", { n: running }) }}</p>
    </template>
    <template v-else>
      <p class="m-0 break-words">{{ t("sessions.deleteConfirm", { name: sessions[0].label }) }}</p>
      <p v-if="running" class="m-0 break-words" data-test="delete-running">{{ t("sessionDelete.running") }}</p>
    </template>
    <p v-if="unsaved" class="m-0 break-words" data-test="delete-unsaved">{{ t("sessionDelete.unsaved", { titles: unsaved }) }}</p>
    <template v-if="about">
      <div v-if="joined.length" class="flex flex-col gap-1" data-test="delete-joined">
        <p class="m-0 break-words">{{ say("joined", { n: joined.length }) }}</p>
        <ul v-if="!many" class="m-0 pl-4 kt-text-caption">
          <li v-for="(title, index) in firstOf(joined)" :key="index" class="break-words">{{ title }}</li>
          <li v-if="joined.length > firstOf(joined).length" class="list-none text-secondary">{{ t("sessionDelete.several.more", { n: joined.length - firstOf(joined).length }) }}</li>
        </ul>
      </div>
      <p v-if="about.shown_elsewhere && (many || about.files)" class="m-0 kt-text-caption text-secondary" data-test="delete-files-shared">{{ say("shared") }}</p>
      <div v-if="offers.length" class="flex flex-col gap-0.5">
        <label class="inline-flex items-start gap-2 cursor-pointer select-none" data-test="delete-files">
          <input type="checkbox" class="mt-1 shrink-0 w-3.5 h-3.5 rounded border-warm-300 dark:border-warm-600 accent-iolite cursor-pointer" @change="$emit('artifacts', $event.target.checked)" />
          <span class="flex flex-col"
            ><span v-for="offer in offers" :key="offer">{{ offer }}</span></span
          >
        </label>
        <p class="m-0 pl-5.5 kt-text-caption text-secondary">{{ t("sessionDelete.filesStay") }}</p>
      </div>
      <p v-if="about.pearls" class="m-0 kt-text-caption text-secondary" data-test="delete-pearls">{{ say("pearls", { n: about.pearls }) }}</p>
      <p v-if="about.node" class="m-0 kt-text-caption text-secondary" data-test="delete-machine">{{ machines }}</p>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { sessionAPI } from "@/platform/api/api"
import { textTitles } from "@/features/canvas/waiting/waitingTexts"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { machineName } from "@/state/machines/machineName"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The question before one or several `sessions` (`name`, `label`, `live`) are deleted: what goes, what
 * stays, and `artifacts` tells whether their files go too.
 */
const props = defineProps({ sessions: { type: Array, required: true } })
defineEmits(["artifacts"])
const { t } = useI18n()
const NAMED = 5
const about = ref(null)
const many = props.sessions.length > 1
// One name more takes no more room than the line that counts the rest.
const firstOf = (all) => (all.length > NAMED + 1 ? all.slice(0, NAMED) : all)
const named = firstOf(props.sessions)
const running = props.sessions.filter((one) => one.live).length
const unsaved = props.sessions
  .map((one) => textTitles(one.name))
  .filter(Boolean)
  .join(", ")
const say = (key, values) => t(`sessionDelete.${many ? "several." : ""}${key}`, values)
/** What was joined into the sessions, by title: it goes with them. */
const joined = computed(() => about.value?.joined || [])
// Of several the answer counts only the files that go.
const files = computed(() => (about.value?.shown_elsewhere && !many ? 0 : about.value?.files))
/** What the box deletes: its files, the desktops of its creatures, what a machine that is away may have. */
const offers = computed(() => {
  const { bytes, desks, node, node_away: away, shown_elsewhere: shown } = about.value
  const lines = []
  if (files.value) {
    lines.push(say(desks ? "filesAndDesks" : "files", { n: files.value, size: formatBytes(bytes), desks }))
  } else if (desks) lines.push(say("desks", { n: desks }))
  if (away && !shown && !files.value) lines.push(say("filesAway", { machine: node }))
  return lines
})
/** Which copies on machines go now, and which once their machine is back. */
const machines = computed(() => {
  const { node, node_away: away, nodes_now: now } = about.value
  const line = say(away ? "machineAway" : "machine", { machine: node })
  if (!now?.length) return line
  const names = now.map((one) => machineName(one, t))
  return `${t("sessionDelete.machineNow", { machines: names.join(", ") })} ${line}`
})

onMounted(async () => {
  try {
    const names = props.sessions.map((one) => one.name)
    about.value = many ? await sessionAPI.describeDeletions(names) : await sessionAPI.describeDeletion(names[0])
  } catch {
    // Without an answer only the session is deleted.
  }
})
</script>
