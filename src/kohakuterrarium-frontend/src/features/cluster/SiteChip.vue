<template>
  <span v-if="!hidden" class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full kt-text-micro font-medium leading-none shrink-0" :class="chipClasses" :title="gone ? t('machine.away', { machine: full }) : full">
    <span v-if="gone" class="i-carbon-cloud-offline shrink-0 w-2.5 h-2.5 -ml-px" role="img" :aria-label="t('machine.awayShort')" />
    <span v-else class="w-1.5 h-1.5 rounded-full shrink-0" :class="dotColor" />
    <span class="truncate py-0.5 -my-0.5">{{ label }}</span>
  </span>
</template>

<script setup>
import { computed } from "vue"

import { machineName } from "@/state/machines/machineName"
import { useClusterStore } from "@/state/machines/cluster"
import { placeOf } from "@/platform/api/placeNode"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  /** Wire-side node_id ("_host" / "worker-1"), or the node of a place where only tools work. */
  nodeId: { type: String, default: "" },
  /**
   * Hide the chip in standalone mode (most common usage in tables).
   * Pass ``always`` to force-render — used in Settings → Sites.
   */
  alwaysShow: { type: Boolean, default: false },
})

const cluster = useClusterStore()
const { t } = useI18n()

const hidden = computed(() => {
  if (props.alwaysShow || placeOf(props.nodeId)) return false
  // Hide in standalone or single-site labs — chip carries no info.
  return !cluster.isCluster || cluster.siteCount < 2
})

const label = computed(() => machineName(props.nodeId, t))
/** A place with its address, since anybody may have chosen its name. */
const full = computed(() => {
  const at = placeOf(props.nodeId)?.place
  return at && at !== label.value ? `${label.value} · ${at}` : label.value
})

const gone = computed(() => !cluster.isThere(props.nodeId))

const palette = computed(() => cluster.colorFor(props.nodeId))

const chipClasses = computed(() => {
  // The cluster store assigns one of these palette tokens.
  // Frontend palette: neutral / teal / amber / iolite / rose / violet / cyan / lime.
  switch (palette.value) {
    case "neutral":
      return "bg-warm-200 text-warm-700 dark:bg-warm-800 dark:text-warm-300"
    case "teal":
      return "bg-aquamarine/15 text-aquamarine-shadow dark:text-aquamarine-light"
    case "amber":
      return "bg-amber/15 text-amber-shadow dark:text-amber-light"
    case "iolite":
      return "bg-iolite/15 text-iolite-shadow dark:text-iolite-light"
    case "rose":
      return "bg-rose/15 text-warm-700 dark:text-warm-200"
    case "violet":
      return "bg-violet/15 text-warm-700 dark:text-warm-200"
    case "cyan":
      return "bg-cyan/15 text-warm-700 dark:text-warm-200"
    case "lime":
      return "bg-lime/15 text-warm-700 dark:text-warm-200"
    default:
      return "bg-warm-200 text-warm-700 dark:bg-warm-800 dark:text-warm-300"
  }
})

const dotColor = computed(() => {
  switch (palette.value) {
    case "neutral":
      return "bg-warm-500"
    case "teal":
      return "bg-aquamarine"
    case "amber":
      return "bg-amber"
    case "iolite":
      return "bg-iolite-mark"
    case "rose":
      return "bg-rose"
    case "violet":
      return "bg-violet"
    case "cyan":
      return "bg-cyan"
    case "lime":
      return "bg-lime"
    default:
      return "bg-warm-500"
  }
})
</script>
