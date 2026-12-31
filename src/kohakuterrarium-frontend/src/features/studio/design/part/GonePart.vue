<template>
  <div class="st-body">
    <section class="st-part" role="alert" data-test="design-part-gone">
      <PartHead icon="i-carbon-warning" :title="t(gone ? 'part.gone' : 'part.unread')" />
      <p class="kt-text-body whitespace-pre-line [overflow-wrap:anywhere]">{{ why }}</p>
      <p v-if="gone && (removable || base)" class="st-mute kt-text-caption mt-2">{{ base ? t("part.gone.base", { name: base }) : t("part.gone.hint") }}</p>
    </section>
    <slot />
  </div>
</template>

<script setup>
import PartHead from "@/features/studio/design/part/PartHead.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The page of a part that nobody has any more, or that cannot be read; the slot stands below. */
defineProps({
  why: { type: String, required: true },
  gone: { type: Boolean, default: false },
  /** Whether it can be taken out here. */
  removable: { type: Boolean, default: false },
  /** The creature it is inherited from, where it can be taken out instead. */
  base: { type: String, default: "" },
})

const { t } = useI18n()
</script>
