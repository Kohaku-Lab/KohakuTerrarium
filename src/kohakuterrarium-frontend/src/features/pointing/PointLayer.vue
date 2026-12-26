<template>
  <Teleport v-if="step" to="body">
    <div class="kt-v2 kt-point" data-over-all data-test="point">
      <div v-show="box" class="kt-point__frame" :style="box?.frame" aria-hidden="true" data-test="point-frame" />
      <section v-show="box" ref="note" class="kt-point__note kt-v2-float kt-v2-edge border" :style="box?.note" role="status" data-test="point-note">
        <p class="m-0 kt-point__text text-warm-800 dark:text-warm-100">{{ words }}</p>
        <div class="mt-2.5 flex items-center gap-3">
          <span v-if="progress.of > 1 && !guide.lesson" class="flex-1 min-w-0 flex gap-1" role="img" :aria-label="`${progress.at + 1} / ${progress.of}`"><i v-for="n in progress.of" :key="n" class="flex-1 max-w-4 h-1 rounded-full" :class="n <= progress.at ? 'bg-sage' : n === progress.at + 1 ? 'bg-iolite-mark' : 'bg-warm-300 dark:bg-warm-600'" /></span>
          <span v-else class="flex-1" />
          <button v-if="!last" type="button" :class="[LINK, 'shrink-0']" data-test="point-end" @click="end">{{ closes }}</button>
          <button v-if="step.done === 'next' && !first" ref="onward" type="button" :class="[PRIMARY, 'shrink-0']" data-test="point-next" @click="next">{{ t(last ? "point.done" : "point.next") }}</button>
        </div>
      </section>
      <section v-if="waits" :style="{ bottom: waitAt }" class="kt-point__wait kt-v2-float kt-v2-edge border" role="status" data-test="point-wait">
        <span class="text-warm-700 dark:text-warm-200">{{ t("point.wait") }}</span>
        <button type="button" :class="LINK" @click="end">{{ closes }}</button>
      </section>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { LINK, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import { DIALOG, FIELD, end, guide, isMade, isOf, isPassed, isWriting, next, openDialogs, progress, skipTo, skipToView, step, wayTo } from "@/features/pointing/pointing"
import { aboveBars, around } from "@/features/pointing/where"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { ownPx, ownRect, ownScreen } from "@/platform/device/pageZoom"
import { useShellKind } from "@/platform/device/useShellKind"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"
import { smoothScroll } from "@/platform/device/motion"

/** The frame around the control of the step, with its line of text; everything stays usable. */
const { t } = useI18n()
const tabs = useTabsStore()
const { byFinger } = useShellKind()
// The part of the page under a keyboard that lies over it.
const { covered } = useSoftKeyboard()
const heightInView = () => window.innerHeight - covered.value
// Something has to be opened before the control of the step is there.
const first = ref(false)
const last = computed(() => !first.value && step.value?.done === "next" && progress.value.at === progress.value.of - 1)
/** What the note says; a lesson that begins with opening something says there what it is for. */
const words = computed(() => {
  const { lesson } = guide
  if (first.value) {
    const way = step.value.way || (progress.value.at ? "" : "after")
    return t(lesson && way ? `lesson.${lesson}.${way}` : "point.first")
  }
  return lesson ? t(`lesson.${lesson}.${step.value.say}`) : step.value.text
})
const closes = computed(() => t(guide.lesson ? "lesson.skip" : "common.close"))
const box = ref(null)
const note = ref(null)
const onward = ref(null)
// The control is not there yet: the page loads, or the user signs in elsewhere.
const waits = ref(false)
const waitAt = ref("")
let frame = 0
let since = 0
let found = null
// Whether the control of the step was there already.
let met = false
// The control pressed last, as long as it is still to be seen.
let used = null
// The user pressed something in the control of a step that is only read.
let acted = false
// Where a press began: a line is drawn from a control to somewhere else.
let pressed = false
// The tab a lesson waits in; on another one it says nothing.
let home = ""
// The user moves the page: from here on it stays where they put it.
let moved = false
let broughtAt = 0

/** Every frame while a step is shown: the page may scroll, fold or load meanwhile. */
function follow() {
  if (!step.value) return
  frame = requestAnimationFrame(follow)
  if (!used?.getBoundingClientRect().width) used = null
  if (isMade(step.value) || (!found && isPassed(step.value, used))) return next()
  const way = wayTo(step.value.control)
  // What was just opened needs a moment to show what is in it.
  const control = way?.first && performance.now() - (since || performance.now()) < OPENS_MS ? null : way?.element
  if (!control) {
    if (found && !first.value && (step.value.done === "gone" || (step.value.done === "next" && acted))) return next()
    if (found) leave()
    since ||= performance.now()
    const waited = performance.now() - since
    if (met && waited > OPENS_MS && skipToView()) return
    waits.value = waited > WAIT_MS && (!guide.lesson || tabs.activeId === home)
    const bars = [...document.querySelectorAll("[data-bottom-bar]")]
    waitAt.value = aboveBars(
      bars.map((bar) => bar.getBoundingClientRect()),
      heightInView(),
    )
    return (box.value = null)
  }
  if (isCovered(control)) return (box.value = null)
  if (!way.first) since = 0
  first.value = way.first
  if (!way.first) met = true
  home = tabs.activeId
  waits.value = false
  const rect = control.getBoundingClientRect()
  if (control !== found) meet(control)
  // What is above it may load later and push it away.
  else if (!moved && !isWhole(rect) && performance.now() - broughtAt > AGAIN_MS) bring(control)
  // A field, and one with a list that opens below it.
  const field = step.value.done === "filled" || Boolean(control.querySelector('[role="combobox"]'))
  const noted = note.value && ownRect(note.value.getBoundingClientRect())
  const places = around(ownRect(rect), noted, { width: ownScreen().width, height: ownPx(heightInView()), field, beside: step.value.done === "did" && rect.width < SMALL })
  if (JSON.stringify(places) !== JSON.stringify(box.value)) box.value = places
}

/** The control is here now: bring it into view, and to the keyboard. */
function meet(control) {
  leave()
  found = control
  moved = false
  control.dataset.pointed = ""
  bring(control)
  // A focused field would bring up the keyboard of a phone over the text.
  if (byFinger.value || isWriting(control)) return
  const field = control.matches(FIELD) || control.querySelector(FIELD)
  if (step.value.done === "next" && !first.value && !field) onward.value?.focus({ preventScroll: true })
  else focusable(control)?.focus({ preventScroll: true })
}

function bring(control) {
  broughtAt = performance.now()
  control.scrollIntoView({ block: "center", behavior: smoothScroll() })
}

/** Whether it can be seen from top to bottom, or is too tall for that. */
const isWhole = ({ top, bottom }) => (top >= 0 && bottom <= heightInView()) || bottom - top > heightInView()

/** Whether a dialog, such as a question before something is deleted, lies over it. */
function isCovered(control) {
  const dialogs = openDialogs()
  return dialogs.length > 0 && !dialogs.some((one) => one.contains(control))
}

function leave() {
  if (found) delete found.dataset.pointed
  found = null
}

const SMALL = 48
const OPENS_MS = 500
// Shorter waits show nothing.
const WAIT_MS = 1500
// Longer than a smooth scroll takes.
const AGAIN_MS = 700
const FOCUSABLE = "button, input, select, textarea, a[href], [tabindex]"
const focusable = (control) => (control.matches(FOCUSABLE) ? control : control.querySelector(FOCUSABLE))

/** After the event: the control itself has to take it before the page moves on. */
function goOn() {
  const over = step.value
  used = found
  setTimeout(() => step.value === over && next())
}

function onClick(event) {
  // A scroll by finger is no click, so it ends nothing.
  if (note.value?.contains(event.target)) return
  const own = found?.contains(event.target) || (found && !first.value && isOf(event.target, step.value.control))
  if (!own && !skipTo(event.target)) {
    if (found && !isBeside(event.target)) end()
    return
  }
  if (first.value) return
  if (step.value.done === "click") goOn()
  // What is only read may be used as well, and leave the page by that.
  else if (step.value.done === "next") acted = true
}
/**
 * Whether a press on `target` belongs to the step: a line drawn from its control, the options
 * of a field, another part of the same dialog, or a dialog over it.
 */
function isBeside(target) {
  if (pressed || target.closest?.(".el-popper") || isCovered(found)) return true
  return Boolean(found.closest(DIALOG)?.contains(target))
}
const onPress = (event) => (pressed = Boolean(found?.contains(event.target)))
function onChange(event) {
  if (step.value.done === "filled" && !first.value && found?.contains(event.target) && event.target.value) goOn()
}
function onKey(event) {
  if (event.key === "Escape") end()
  else onMove()
}
const onMove = () => (moved = true)

const LISTENERS = { pointerdown: onPress, click: onClick, change: onChange, paste: onPaste, keydown: onKey, wheel: onMove, touchmove: onMove }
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

function begin() {
  leave()
  box.value = null
  waits.value = first.value = met = acted = false
  since = 0
  home = tabs.activeId
  if (!progress.value.at) used = null
  listen(Boolean(step.value))
}

watch(step, begin)
// The page loads this layer with the first step of a guide.
onMounted(begin)
onBeforeUnmount(() => {
  leave()
  listen(false)
})
</script>

<style scoped>
.kt-point {
  position: fixed;
  inset: 0 0 var(--kt-keyboard, 0px);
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
  font-size: var(--kt-fs-emphasis);
  line-height: 1.5;
  text-wrap: pretty;
}
.kt-point__wait {
  position: absolute;
  left: 50%;
  display: flex;
  gap: 14px;
  align-items: center;
  width: max-content;
  max-width: calc(100vw - 24px);
  padding: 10px 14px;
  border-radius: 12px;
  font-size: var(--kt-fs-body);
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
