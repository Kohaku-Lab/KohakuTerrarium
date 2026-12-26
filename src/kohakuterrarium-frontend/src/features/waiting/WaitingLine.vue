<template>
  <button v-if="asks.length" type="button" class="flex items-center gap-1 min-w-0 text-left hover:underline" :class="quiet ? 'text-warm-600 dark:text-warm-300' : 'font-medium text-amber-shadow dark:text-amber-light'" :title="title" data-test="waiting-line" @click.stop="$emit('pick', asks[0])">
    <span v-if="!marked" class="shrink-0" :class="asks[0].drive ? 'i-carbon-stop-outline text-warm-500' : quiet ? OPEN_SIGN : ASKS_SIGN" />
    <!-- The words go out of sight as a whole where they would be a letter or two. -->
    <span class="min-w-0 max-h-[1lh] overflow-hidden flex flex-wrap"
      ><span class="w-px h-[1lh] -mr-px" /><span class="min-w-12 max-w-full truncate">{{ lines[0] }}</span></span
    >
    <span v-if="more" class="shrink-0" data-test="waiting-line-more">+{{ more }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { ASKS_SIGN, OPEN_SIGN } from "@/design/signs"
import { waitLine } from "@/state/waiting/approval"
import { isPatient } from "@/features/questions/model"
import { openCount } from "@/features/waiting/model"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Who waits for the user and for what, on one line: the first of `asks` (items
 * of `useWaiting`), "+2" for the rest, all of them in the tooltip. `name` is
 * the creature the place already names; it is quiet when nobody stands still for the first; a `marked` place has the sign already. A click emits `pick` with the first.
 */
const props = defineProps({ asks: { type: Array, required: true }, name: { type: String, default: "" }, marked: { type: Boolean, default: false } })
defineEmits(["pick"])

const { t } = useI18n()
const quiet = computed(() => isPatient(props.asks[0]))
const lines = computed(() => props.asks.map((ask) => waitLine(ask, props.name, t)))
const later = ({ awayAt }) => (awayAt ? ` · ${t("interaction.getsLater", { machine: awayAt })}` : "")
const title = computed(() => lines.value.map((line, i) => line + later(props.asks[i])).join("\n"))
const more = computed(() => openCount(props.asks) - 1)
</script>
