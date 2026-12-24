<template>
  <!-- Toast notifications are shown by the store; this renderer is the
       inline ``surface=chat`` form. -->
  <div class="ui-event-card" :class="['accent-' + (spec.level || 'info')]">
    <div class="ui-event-header">
      <span :class="notificationIconClass(spec.level)" class="kt-text-body" />
      <span class="kt-text-body font-medium">{{ spec.title || levelLabel }}</span>
    </div>
    <div class="kt-text-body py-1 px-1">{{ spec.text || "" }}</div>
    <div v-if="spec.action && !isResolved" class="mt-2">
      <el-button :type="confirmButtonType(spec.action.style)" size="small" @click="host.send(spec.action.id, {})">
        {{ spec.action.label || spec.action.id }}
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"
import { ElButton } from "element-plus"

import { confirmButtonType, notificationIconClass, useResolution } from "./legacyShared.js"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  widget: { type: Object, required: true },
  host: { type: Object, required: true },
})

const spec = computed(() => props.widget.spec || {})
const { isResolved } = useResolution(props)
const { t } = useI18n()
const LEVELS = ["info", "success", "warning", "error"]
const levelLabel = computed(() => {
  const level = spec.value.level || "info"
  return LEVELS.includes(level) ? t(`chat.widget.level.${level}`) : level
})
</script>
