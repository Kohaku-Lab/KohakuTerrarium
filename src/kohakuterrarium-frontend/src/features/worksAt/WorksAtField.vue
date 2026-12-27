<template>
  <div class="flex flex-col gap-1.5" data-test="works-at">
    <span v-if="label" class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ label }}</span>
    <button type="button" class="kt-v2-edge kt-v2-panel w-full min-h-9 [@media(pointer:coarse)]:min-h-12 px-3 py-1.5 flex items-center gap-2.5 text-left rounded-lg border hover:border-iolite/50 disabled:opacity-60" :aria-expanded="open" :aria-label="`${t('worksAt.title')}: ${chosenName || said}`" :disabled="disabled" data-test="works-at-open" @click="open = !open">
      <span class="shrink-0 text-warm-500" :class="place ? 'i-carbon-bare-metal-server' : node === '_host' ? 'i-carbon-laptop' : 'i-carbon-virtual-machine'" />
      <span class="min-w-0 flex-1 truncate kt-text-body text-warm-800 dark:text-warm-100"
        >{{ chosenName }}<span v-if="said" class="text-warm-500">{{ chosenName ? " · " : "" }}{{ said }}</span></span
      >
      <span class="shrink-0 text-warm-500" :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" />
    </button>
    <PlaceList v-if="open" :node="node" :place="place" :disabled="disabled" @chosen="chosen" @add="adding = true" />
    <AddPlace v-if="adding" :node="node" @close="adding = false" @added="added" @left="$emit('left')" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import { signsShown } from "@/design/format/signs"
import AddPlace from "@/features/worksAt/AddPlace.vue"
import PlaceList from "@/features/worksAt/PlaceList.vue"
import { placeLabel, placeNode } from "@/platform/api/placeNode"
import { useI18n } from "@/platform/i18n/i18n"
import { useClusterStore } from "@/state/machines/cluster"
import { machineName } from "@/state/machines/machineName"
import { usePlacesStore } from "@/state/places/places"

/**
 * Where something new works, as one line that opens the list. `node` is the machine it
 * lives on and `place` the place of its tools, "" for the same machine. `chosen` gives
 * `{node, place, folder}`; `left` is told when the user goes to Settings from here, and
 * `gone` when the machine has left: another one is asked for, never taken instead.
 */
const props = defineProps({
  node: { type: String, default: "_host" },
  place: { type: String, default: "" },
  label: { type: String, default: "" },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(["chosen", "left", "gone"])

const { t } = useI18n()
const places = usePlacesStore()
const cluster = useClusterStore()
const open = ref(false)
const adding = ref(false)
onMounted(() => places.refresh())
const isGone = computed(() => cluster.isCluster && !cluster.getSite(props.node))
watch(isGone, (gone) => gone && props.node && emit("gone"), { immediate: true })

const chosenPlace = computed(() => places.choiceOf(props.place))
const chosenName = computed(() => signsShown(props.place ? chosenPlace.value?.name || placeLabel(placeNode(props.node, props.place)) : isGone.value ? "" : machineName(props.node, t)))
const said = computed(() => (isGone.value ? t("site.select") : props.place ? t("worksAt.toolsOnly") : props.node === "_host" ? "" : t("worksAt.whole")))

function chosen(choice) {
  if (choice.node === props.node) open.value = false
  emit("chosen", choice)
}

function added({ place, folder }) {
  open.value = false
  emit("chosen", { node: props.node, place, folder })
}
</script>
