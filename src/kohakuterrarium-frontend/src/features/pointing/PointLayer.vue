<template>
  <Teleport v-if="step" to="body">
    <div class="kt-v2 kt-point" data-test="point">
      <div v-show="box" class="kt-point__frame" :style="box?.frame" aria-hidden="true" data-test="point-frame" />
      <section v-show="box" ref="note" class="kt-point__note kt-v2-float kt-v2-edge border" :style="box?.note" role="status" data-test="point-note">
        <p class="m-0 kt-point__text text-warm-800 dark:text-warm-100">{{ step.text }}</p>
        <div class="mt-2.5 flex items-center gap-3">
          <span v-if="progress.of > 1" class="flex gap-1" role="img" :aria-label="`${progress.at + 1} / ${progress.of}`"><i v-for="n in progress.of" :key="n" class="w-4 h-1 rounded-full" :class="n <= progress.at ? 'bg-sage' : n === progress.at + 1 ? 'bg-iolite-mark' : 'bg-warm-300 dark:bg-warm-600'" /></span>
          <span class="flex-1" />
          <button v-if="!last" type="button" :class="LINK" data-test="point-end" @click="end">{{ t("common.close") }}</button>
          <button v-if="step.done === 'next'" ref="onward" type="button" :class="PRIMARY" data-test="point-next" @click="next">{{ t(last ? "point.done" : "point.next") }}</button>
        </div>
      </section>
      <section v-if="waits" class="kt-point__wait kt-v2-float kt-v2-edge border" role="status" data-test="point-wait">
        <span class="text-warm-700 dark:text-warm-200">{{ t("point.wait") }}</span>
        <button type="button" :class="LINK" @click="end">{{ t("common.close") }}</button>
      </section>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"

import { LINK, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import { elementOf, end, isPassed, next, progress, skipTo, step } from "@/features/pointing/pointing"
import { around } from "@/features/pointing/where"
import { useI18n } from "@/platform/i18n/i18n"
import { useShellKind } from "@/platform/device/useShellKind"

/** The frame around the control of the step, with its line of text; everything stays usable. */
const { t } = useI18n()
const { byFinger } = useShellKind()
const last = computed(() => step.value?.done === "next" && progress.value.at === progress.value.of - 1)
const box = ref(null)
const note = ref(null)
const onward = ref(null)
// The control is not there yet: the page loads, or the user signs in elsewhere.
const waits = ref(false)
let frame = 0
let since = 0
let found = null

/** Every frame while a step is shown: the page may scroll, fold or load meanwhile. */
function follow() {
  if (!step.value) return
  frame = requestAnimationFrame(follow)
  const control = elementOf(step.value.control)
  if (!control) {
    if (isPassed(step.value)) return next()
    if (found) leave()
    since ||= performance.now()
    waits.value = performance.now() - since > WAIT_MS
    return (box.value = null)
  }
  since = 0
  waits.value = false
  const rect = control.getBoundingClientRect()
  if (control !== found) meet(control)
  const places = around(rect, note.value?.getBoundingClientRect(), { width: window.innerWidth, height: window.innerHeight, field: step.value.done === "filled" })
  if (JSON.stringify(places) !== JSON.stringify(box.value)) box.value = places
}

/** The control is here now: bring it into view, and to the keyboard. */
function meet(control) {
  found = control
  control.dataset.pointed = ""
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches
  control.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" })
  // A focused field would bring up the keyboard of a phone over the text.
  if (byFinger.value) return
  if (step.value.done === "next") onward.value?.focus({ preventScroll: true })
  else focusable(control)?.focus({ preventScroll: true })
}

function leave() {
  if (found) delete found.dataset.pointed
  found = null
}

// Shorter waits show nothing.
const WAIT_MS = 1500
const FOCUSABLE = "button, input, select, textarea, a[href], [tabindex]"
const focusable = (control) => (control.matches(FOCUSABLE) ? control : control.querySelector(FOCUSABLE))

function onClick(event) {
  // A scroll by finger is no click, so it ends nothing.
  if (note.value?.contains(event.target)) return
  // While it waits, the user may have to press other things.
  if (!found?.contains(event.target) && !skipTo(event.target)) return found && end()
  if (step.value.done === "click") next()
}
function onChange(event) {
  if (step.value.done === "filled" && found?.contains(event.target) && event.target.value) next()
}
function onKey(event) {
  if (event.key === "Escape") end()
}

const LISTENERS = { click: onClick, change: onChange, paste: onPaste, keydown: onKey }
function onPaste(event) {
  // The field has the text after this event.
  if (found?.contains(event.target)) setTimeout(() => step.value && onChange(event))
}

function listen(on) {
  cancelAnimationFrame(frame)
  for (const [name, handler] of Object.entries(LISTENERS)) {
    window.removeEventListener(name, handler, true)
    if (on) window.addEventListener(name, handler, true)
  }
  if (on) follow()
}

watch(
  step,
  (now) => {
    leave()
    box.value = null
    waits.value = false
    since = 0
    listen(Boolean(now))
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  leave()
  listen(false)
})
</script>

<style scoped>
.kt-point {
  position: fixed;
  inset: 0;
  z-index: 4000;
  overflow: hidden;
  pointer-events: none;
}
.kt-point__frame {
  position: absolute;
  border-radius: 10px;
  box-shadow: 0 0 0 200vmax rgb(20 17 14 / 0.2);
  outline: 2px solid var(--kg-mark-iolite);
}
:global(html.dark .kt-point__frame) {
  box-shadow: 0 0 0 200vmax rgb(10 8 6 / 0.36);
}
/* The frame says where the keyboard is; a second ring inside it would be one too many. */
:global([data-pointed]:focus-visible),
:global([data-pointed] :focus-visible) {
  outline: none !important;
}
/* As large as the text of a chat. */
.kt-point__text {
  font-size: 1rem;
  line-height: 1.5;
}
.kt-point__wait {
  position: absolute;
  bottom: calc(16px + env(safe-area-inset-bottom));
  left: 50%;
  display: flex;
  gap: 14px;
  align-items: center;
  width: max-content;
  max-width: calc(100vw - 24px);
  padding: 10px 14px;
  border-radius: 12px;
  font-size: 0.875rem;
  transform: translateX(-50%);
  pointer-events: auto;
}
.kt-point__note {
  position: absolute;
  width: min(22rem, calc(100vw - 24px));
  padding: 12px 14px;
  border-radius: 12px;
  box-shadow: 0 6px 24px rgb(20 17 14 / 0.18);
  pointer-events: auto;
}
@media (prefers-reduced-motion: no-preference) {
  .kt-point__frame,
  .kt-point__note {
    animation: kt-point-in 160ms ease-out;
  }
}
@keyframes kt-point-in {
  from {
    opacity: 0;
  }
}
</style>
