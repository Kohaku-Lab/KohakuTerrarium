<template>
  <div class="ui-event-card" :class="['accent-' + (spec.accent || 'warning'), isResolved ? 'ui-event-done' : 'ui-event-open']" role="group" :aria-label="heard || null">
    <div class="ui-event-header">
      <span class="kt-text-body" :class="ASKS_SIGN" />
      <span class="kt-text-body font-medium text-[var(--kg-ink-amber)]">{{ t("chat.widget.confirm") }}</span>
      <SiteChip v-if="where" :node-id="where" always-show data-test="confirm-machine" />
      <span v-if="isResolved" class="kt-text-micro text-warm-400 ml-auto">{{ resolvedLabel }}</span>
    </div>
    <div v-if="words.prompt" class="ui-event-prompt kt-text-body py-2 font-medium" data-test="confirm-prompt">{{ words.prompt }}</div>
    <div v-if="spec.detail" class="ui-event-shrinks mb-2">
      <pre ref="detailEl" class="ui-event-detail" tabindex="0" data-test="confirm-detail" @scroll.passive="measure">{{ spec.detail }}</pre>
      <div v-if="moreBelow" class="mt-1 flex items-center gap-1 kt-text-caption text-amber-shadow dark:text-amber-light" data-test="confirm-detail-more"><span class="i-carbon-arrow-down" />{{ t("interaction.scrollAll") }}</div>
    </div>
    <div v-if="spec.truncated" class="mb-2 kt-text-caption text-coral" data-test="confirm-cut">{{ t("interaction.cut") }}</div>
    <div v-if="spec.cwd && !isResolved" class="mb-2 kt-text-caption text-warm-500 break-words" data-test="confirm-cwd">{{ t("interaction.runsIn", { path: spec.cwd }) }}</div>
    <div v-if="!isResolved" ref="keysEl" class="flex gap-2 flex-wrap" :class="ready ? '' : 'opacity-60'">
      <el-button v-for="opt in words.options" :key="opt.id" :type="buttonOf(opt).type" :plain="buttonOf(opt).plain" :class="buttonOf(opt).tone" :aria-disabled="!ready" @click="guard(() => host.send(opt.id, {}))">{{ opt.label || opt.id }}</el-button>
    </div>
    <div v-else-if="repliedActionId" class="kt-text-body text-warm-500" data-test="ui-event-answer">→ {{ answerLine(widget, t) }}</div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"
import { ElButton } from "element-plus"

import { ASKS_SIGN } from "@/design/signs"
import { answerLine, confirmButtonType, useResolution } from "./legacyShared.js"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { approvalOf, confirmWords } from "@/state/waiting/approval"
import { useSettledTap } from "@/state/waiting/useSettledTap"
import { placeNode } from "@/platform/api/placeNode"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  widget: { type: Object, required: true },
  host: { type: Object, required: true },
})

const spec = computed(() => props.widget.spec || {})
/** Where the call runs, when that is elsewhere: the place it is asked for, else the machine of the creature. */
const where = computed(() => (spec.value.at ? placeNode("", spec.value.at) : props.widget.machine))
const { isResolved, resolvedLabel, repliedActionId } = useResolution(props)
const { t } = useI18n()
const keysEl = ref(null)
const { ready, guard } = useSettledTap(keysEl)
const words = computed(() => confirmWords(spec.value, t))
// Whoever comes to the buttons hears what is asked, and that the answer waits for a machine.
const heard = computed(() => {
  const machine = !isResolved.value && props.widget.resolution?.awayAt
  return [words.value.prompt, machine && t("interaction.getsLater", { machine })].filter(Boolean).join(" · ")
})
const approval = computed(() => approvalOf({ uiEventType: "confirm", payload: spec.value }))

/** An approval shows Allow once filled and Deny as a quiet red word; any other prompt shows its default filled. */
function buttonOf({ id, style }) {
  if (!approval.value) return { type: confirmButtonType(style), plain: id !== (spec.value.default || ""), tone: "" }
  if (id === approval.value.allow) return { type: "primary", plain: false, tone: "" }
  const tone = id === approval.value.deny ? "!border-coral/50 !text-coral-shadow dark:!text-coral-light" : ""
  return { type: "", plain: true, tone }
}

// Whether part of the detail lies below the visible box.
const detailEl = ref(null)
const moreBelow = ref(false)
let observer = null
function measure() {
  const el = detailEl.value
  moreBelow.value = !!el && el.scrollHeight - el.scrollTop - el.clientHeight > 4
}
onMounted(() => {
  measure()
  if (!detailEl.value || typeof ResizeObserver === "undefined") return
  observer = new ResizeObserver(measure)
  observer.observe(detailEl.value)
})
onBeforeUnmount(() => observer?.disconnect())
</script>
