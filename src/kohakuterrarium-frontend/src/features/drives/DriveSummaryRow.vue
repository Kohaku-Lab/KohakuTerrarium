<template>
  <button type="button" class="drive-row w-full text-left flex flex-col gap-1 px-3 py-2 border-l-3 transition-colors" :class="[selected ? 'bg-iolite/10 border-l-iolite' : `${TONE_BORDER[status.tone]} hover:bg-warm-100/60 dark:hover:bg-warm-800/60`]" @click="$emit('select', record.drive_id)">
    <div class="flex items-center gap-2 min-w-0">
      <span :class="[status.icon, TONE_TEXT[status.tone], 'shrink-0 text-sm']" />
      <span class="font-medium text-[13px] text-warm-700 dark:text-warm-200 truncate flex-1">{{ record.title || record.drive_id }}</span>
      <el-tag size="small" effect="plain" class="shrink-0">{{ record.kind }}</el-tag>
    </div>
    <div class="flex items-center gap-2 text-[11px] text-warm-500 dark:text-warm-400 min-w-0">
      <span class="inline-flex items-center gap-1 shrink-0" :class="TONE_TEXT[status.tone]">{{ words.status(record.status) }}</span>
      <span class="truncate">{{ actorLabel(record.owner) }} → {{ names.get(record.assignee_creature_id) || record.assignee_creature_id || t("unassigned") }}</span>
      <span class="flex-1" />
      <span v-if="record.priority" class="shrink-0 font-mono">p{{ record.priority }}</span>
    </div>
    <div v-if="change" class="text-[11px] text-warm-500 dark:text-warm-400 truncate" data-test="drive-change">{{ change }}</div>
    <!-- Attention badges: never rendered as success -->
    <div v-if="badges.length" class="flex flex-wrap gap-1">
      <span v-for="b in badges" :key="b.label" class="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded" :class="TONE_CHIP[b.tone]"> <span :class="b.icon" />{{ b.label }} </span>
    </div>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { useDriveText } from "@/features/drives/store/useDriveText"
import { useNow } from "@/platform/time/useNow"
import { availabilityDisplay, statusDisplay, actorLabel, TONE_BORDER, TONE_CHIP, TONE_TEXT } from "@/features/drives/store/driveStatus"

const props = defineProps({
  record: { type: Object, required: true },
  // Creature names by id, where the list knows them; the id is shown otherwise.
  names: { type: Map, default: () => new Map() },
  selected: { type: Boolean, default: false },
  flags: { type: Object, default: () => ({}) },
})

defineEmits(["select"])

const words = useDriveText()
const { t } = words

const now = useNow(30000)
const status = computed(() => statusDisplay(props.record.status))
const change = computed(() => words.change(props.record, props.names, now.value))

const badges = computed(() => {
  const out = []
  if (props.record.assignment_state === "orphaned") {
    out.push({ label: t("orphaned"), icon: "i-carbon-unlink", tone: "warn" })
  }
  const avail = availabilityDisplay(props.record.availability)
  if (avail) out.push({ label: words.availability(props.record.availability), icon: "i-carbon-plug", tone: avail.tone })
  if (props.flags?.deadLetter) {
    out.push({ label: t("deadLetter"), icon: "i-carbon-warning-square", tone: "bad" })
  } else if (props.flags?.retrying) {
    out.push({ label: t("retrying"), icon: "i-carbon-renew", tone: "warn" })
  }
  return out
})
</script>
