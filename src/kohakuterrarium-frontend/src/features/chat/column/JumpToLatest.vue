<template>
  <div class="jump-latest-rest sticky h-0 z-[5]">
    <Transition name="jump-latest">
      <button v-if="show" type="button" class="jump-latest kt-v2-float kt-v2-edge absolute bottom-2 flex items-center justify-center rounded-full border shadow-md text-warm-700 dark:text-warm-200 hover:text-iolite hover:border-iolite/50" :title="t('chat.jumpToLatest')" :aria-label="t('chat.jumpToLatest')" data-test="jump-to-latest" @click="$emit('jump')"><span class="i-carbon-arrow-down kt-text-title" /></button>
    </Transition>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** The round button over the composer that takes a reader who scrolled up back to the newest message. It lies in the scrolling element, so a swipe that starts on it scrolls. */
defineProps({ show: { type: Boolean, default: false } })
defineEmits(["jump"])
const { t } = useI18n()
</script>

<style scoped>
/* A sticky offset counts from inside the scroller's padding. */
.jump-latest-rest {
  bottom: calc(-1 * var(--kt-v2-tail-clearance, 0px));
}
.jump-latest {
  width: 36px;
  height: 36px;
  /* In the middle, or left of an open window. */
  left: min(50%, 100% - var(--kt-v2-over, 0px) - 0.5rem);
  transform: translateX(-50%);
}
@media (pointer: coarse) {
  .jump-latest {
    width: 44px;
    height: 44px;
    /* Right of the six buttons of an answer, which begin at its left and lie in the middle of a phone. */
    left: min(max(50%, 16.75rem), 100% - var(--kt-v2-over, 0px) - 0.5rem);
  }
}
@media (pointer: coarse) {
  :global(html[data-room-trial] .kt-v2-transcript--room .jump-latest) {
    left: auto;
    right: 0.9375rem;
    transform: none;
  }
}
.jump-latest-enter-active,
.jump-latest-leave-active {
  transition: opacity 0.15s ease 0.1s;
}
.jump-latest-leave-active {
  transition-delay: 0s;
}
.jump-latest-enter-from,
.jump-latest-leave-to {
  opacity: 0;
}
</style>
