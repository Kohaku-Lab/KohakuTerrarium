<template>
  <button v-if="asks.length" type="button" class="flex items-center gap-1 min-w-0 text-left font-medium text-amber-shadow dark:text-amber-light hover:underline" :title="title" data-test="waiting-line" @click.stop="$emit('pick', asks[0])">
    <span v-if="!marked" class="i-carbon-warning-alt text-amber shrink-0" />
    <span class="min-w-0 truncate">{{ lines[0] }}</span>
    <span v-if="more" class="shrink-0" data-test="waiting-line-more">+{{ more }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { waitLine } from "@/components/shell/touch/waiting/approval"
import { openCount } from "@/components/shell/touch/waiting/model"
import { useI18n } from "@/utils/i18n"

/**
 * Who waits for the user and for what, on one line: the first of `asks` (items
 * of `useWaiting`), "+2" for the rest, all of them in the tooltip. `name` is
 * the creature the place already names; a `marked` place has the warning sign already. A click emits `pick` with the first.
 */
const props = defineProps({ asks: { type: Array, required: true }, name: { type: String, default: "" }, marked: { type: Boolean, default: false } })
defineEmits(["pick"])

const { t } = useI18n()
const lines = computed(() => props.asks.map((ask) => waitLine(ask, props.name, t)))
const title = computed(() => lines.value.join("\n"))
const more = computed(() => openCount(props.asks) - 1)
</script>
