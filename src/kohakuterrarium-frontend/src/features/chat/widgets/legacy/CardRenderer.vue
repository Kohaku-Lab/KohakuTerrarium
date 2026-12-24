<template>
  <div class="ui-event-card" :class="['accent-' + (spec.accent || 'neutral'), { 'ui-event-done': isResolved && hasActions, 'ui-event-open': !isResolved && hasActions }]">
    <div class="ui-event-header flex-wrap">
      <span v-if="spec.icon" class="kt-text-body">{{ spec.icon }}</span>
      <span class="min-w-0 kt-text-body font-semibold flex-auto break-words">{{ spec.title || "" }}</span>
      <span v-if="spec.subtitle" class="kt-text-caption text-warm-500">{{ spec.subtitle }}</span>
    </div>
    <div class="ui-event-words">
      <div v-if="spec.body" class="kt-text-body py-2 px-1">
        <MarkdownRenderer :content="spec.body" :breaks="true" :origin="markdownOrigin" />
      </div>
      <div v-if="(spec.fields || []).length" class="grid gap-x-3 gap-y-1 my-2 px-1" :style="{ gridTemplateColumns: anyInlineField ? 'repeat(2, minmax(0, 1fr))' : 'minmax(0, 1fr)' }">
        <div v-for="(f, i) in spec.fields" :key="i" class="min-w-0 kt-text-caption" :style="!f.inline ? { gridColumn: '1 / -1' } : {}">
          <span class="font-semibold text-warm-500">{{ f.label }}:</span> {{ f.value }}
        </div>
      </div>
      <div v-if="spec.footer" class="kt-text-micro text-warm-400 mt-2 px-1 italic">{{ spec.footer }}</div>
    </div>
    <div v-if="hasActions && !isResolved" class="flex gap-2 flex-wrap mt-2 items-center">
      <template v-for="entry in resolvedActions" :key="entry.action.id">
        <el-link v-if="entry.kind === 'link'" :href="entry.href" target="_blank" rel="noopener" type="primary" underline="hover" class="card-link">
          <span class="i-carbon-launch kt-text-body mr-1" />
          {{ entry.action.label || entry.action.id }}
        </el-link>
        <el-button v-else-if="entry.kind === 'button'" :type="confirmButtonType(entry.action.style)" @click="host.send(entry.action.id, {})">
          {{ entry.action.label || entry.action.id }}
        </el-button>
      </template>
    </div>
    <div v-else-if="hasActions && repliedActionId" class="kt-text-body text-warm-500 italic px-1 mt-2" data-test="ui-event-answer">→ {{ optionLabel(spec.actions, repliedActionId) }}</div>
  </div>
</template>

<script setup>
import { computed } from "vue"
import { ElButton, ElLink } from "element-plus"

import { confirmButtonType, optionLabel, useResolution } from "./legacyShared.js"
import { resolvePlatformLink } from "@/platform/links/externalLinks.js"
import MarkdownRenderer from "@/features/chat/markdown/MarkdownRenderer.vue"
import { pageOrigin } from "@/platform/hosts/pageOrigin"

const props = defineProps({
  widget: { type: Object, required: true },
  host: { type: Object, required: true },
})

const spec = computed(() => props.widget.spec || {})
const { isResolved, repliedActionId } = useResolution(props)

const markdownOrigin = computed(() => props.host.origin || pageOrigin())

// A link leads to its address, or is left out when its scheme is not safe; the other actions are buttons.
const resolvedActions = computed(() =>
  (spec.value.actions || []).map((action) => {
    if (action.style !== "link") return { action, kind: "button" }
    const resolved = resolvePlatformLink(action.url, markdownOrigin.value)
    return resolved.href ? { action, kind: "link", href: resolved.href } : { action, kind: "drop" }
  }),
)

const hasActions = computed(() => (spec.value.actions || []).length > 0)
const anyInlineField = computed(() => (spec.value.fields || []).some((f) => f.inline))
</script>
