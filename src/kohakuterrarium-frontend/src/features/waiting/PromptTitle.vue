<template>
  <span class="flex min-w-0 gap-x-[0.3em]" :class="{ 'flex-wrap': wrap }" data-test="prompt-title"
    ><span class="truncate" :class="deed && !wrap ? 'shrink-0 max-w-[45%]' : 'min-w-0'"
      ><b class="font-semibold">{{ shownWho(item) }}</b
      ><template v-if="ask?.subagent"> ({{ ask.subagent }})</template></span
    >{{ " " }}<span :class="wrap ? 'min-w-0' : 'shrink-0'">{{ t(says) }}</span
    ><template v-if="ask?.tool"
      >{{ " " }}<b class="truncate font-semibold" :class="wrap ? 'shrink-0 max-w-full' : deed ? 'min-w-0' : 'shrink-0 max-w-[70%]'" data-test="prompt-tool">{{ deed || ask.tool }}</b></template
    ><SiteChip v-if="wrap && where" :node-id="where" always-show class="self-center" data-test="prompt-machine" /><span v-if="side" class="truncate font-normal kt-text-caption text-warm-600 dark:text-warm-400" :class="wrap ? 'basis-full' : 'min-w-0'" data-test="prompt-side">{{ side }}</span></span
  >
</template>

<script setup>
import { computed } from "vue"

import SiteChip from "@/features/cluster/SiteChip.vue"
import { askOf, deedOf } from "@/state/waiting/approval"
import { generationText } from "@/state/waiting/generationText"
import { creaturesOf, cutOffKey, shownWho } from "@/state/waiting/shownWho"
import { placeNode } from "@/platform/api/placeNode"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Who waits and for what. Where one line is too short, `wrap` lets it take a second one;
 * otherwise the name of the creature is cut, not the tool, and of a deed its end. With room it names the place the call runs at, or another machine, too.
 * Of a comparison in Studio it says which generation of the creature asks.
 */
const props = defineProps({ item: { type: Object, required: true }, wrap: Boolean })
const { t } = useI18n()
const ask = computed(() => askOf(props.item))
const deed = computed(() => (ask.value?.tool ? deedOf(ask.value, t) : ""))
const side = computed(() => (props.item.generation ? generationText(props.item.generation, t) : ""))
/** Where the call runs: the place of the tools, else the machine the creature runs on. */
const where = computed(() => (props.item.message?.payload?.at ? placeNode("", props.item.message.payload.at) : props.item.machine))
const says = computed(() => {
  if (props.item.drive) return "drive.stop.of"
  if (props.item.cutOff) return cutOffKey(props.item, creaturesOf(props.item).length > 1 ? "were" : "was")
  if (deed.value) return "touch.ask.wantsTo"
  if (!ask.value) return "touch.ask.waits"
  return ask.value.tool ? "touch.ask.wantsToRun" : "touch.ask.asksYou"
})
</script>
