<template>
  <button type="button" class="kt-v2-card kt-v2-b max-w-full px-3 py-2 rounded-lg border flex items-center gap-2.5 text-left kt-text-caption text-warm-600 dark:text-warm-300 hover:text-warm-800 dark:hover:text-warm-100" :data-test="`gem-team-${team.id}`">
    <span class="shrink-0 flex items-center gap-1.5">
      <span v-for="{ creature, state } in faces" :key="creature.creature_id" class="relative w-6 h-6 flex items-center justify-center" :title="creature.name">
        <LookFace :id="creature.look" :size="24"><span class="i-carbon-bot kt-text-title" /></LookFace>
        <span class="kt-v2-panel absolute -right-1 -bottom-1 w-3.5 h-3.5 rounded-full flex items-center justify-center"><CreatureMark :state="state" class="kt-text-micro" /></span>
      </span>
      <span v-if="team.members.length > faces.length">+{{ team.members.length - faces.length }}</span>
    </span>
    <span class="min-w-0 flex-1">
      <span class="block truncate kt-text-body text-warm-800 dark:text-warm-100">{{ name }}</span>
      <span v-if="says" class="block" :class="team.members.some((one) => one.state === 'waiting') ? 'text-amber-shadow dark:text-amber-light' : ''" data-test="gem-team-state">{{ says }}</span>
    </span>
    <span class="i-carbon-chevron-right shrink-0" />
  </button>
</template>

<script setup>
import { computed } from "vue"

import CreatureMark from "@/design/marks/CreatureMark.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"
import { useI18n } from "@/platform/i18n/i18n"

/** A team at work for a Gems in one row: the pictures of its members with what each does, what it is about and how far it is. */
const props = defineProps({ team: { type: Object, required: true } })

const MOST = 4

const { t } = useI18n()
const { nameOf } = useSessionNames()
// Who waits for the user is never among those left out.
const faces = computed(() => [...props.team.members].sort((a, b) => (b.state === "waiting") - (a.state === "waiting")).slice(0, MOST))
const name = computed(() => (props.team.own ? props.team.members.map((one) => one.creature.name).join(", ") : nameOf(props.team.id)))
const says = computed(() => (props.team.state === "idle" ? "" : t(`gems.team.${props.team.state}`)))
</script>
