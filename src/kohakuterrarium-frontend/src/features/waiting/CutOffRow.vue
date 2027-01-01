<template>
  <div ref="rowEl" class="flex items-stretch">
    <WaitingRow class="flex-1 min-w-0" :item="item" :session="session" beside @click="$emit('open')" />
    <span class="kt-v2-line shrink-0 flex items-center pl-1 pr-4 border-x-0 border-t-0 border-b">
      <button type="button" class="min-h-11 sm:min-h-8 px-3 border-0 rounded-md bg-iolite text-white kt-text-body font-medium hover:bg-iolite-shadow disabled:opacity-60" :class="ready ? '' : 'opacity-60'" :disabled="going" :aria-disabled="!ready" :data-test="`waiting-go-on-${item.key}`" @click="guard(goOn)">{{ t("node.goOn") }}</button>
    </span>
  </div>
</template>

<script setup>
import { ref } from "vue"

import WaitingRow from "@/features/waiting/WaitingRow.vue"
import { useSettledTap } from "@/state/waiting/useSettledTap"
import { useWaiting } from "@/features/waiting/useWaiting"
import { useI18n } from "@/platform/i18n/i18n"

/** What a restart cut off in one session: the row says whose turn, its button has all of them go on. A tap beside it emits `open`. */
const props = defineProps({ item: { type: Object, required: true }, session: { type: String, default: "" } })
defineEmits(["open"])

const { t } = useI18n()
const waiting = useWaiting()
const rowEl = ref(null)
const { ready, guard } = useSettledTap(rowEl)
const going = ref(false)

async function goOn() {
  going.value = true
  await waiting.goOn(props.item)
  going.value = false
}
</script>
