<template>
  <div class="h-full flex flex-col min-h-0">
    <div class="shrink-0 flex items-center gap-2 px-3 py-1 min-h-9 border-b kt-v2-line kt-text-caption text-warm-500">
      <slot name="head" />
      <span class="flex-1" />
      <KButton v-if="seen && usable && isCompact" size="sm" icon="i-carbon-keyboard" :aria-label="t('side.screen.keyboard')" @click="viewEl?.focus()" />
      <KButton v-if="seen && screen.deaf != null" size="sm" :icon="sound.on.value ? 'i-carbon-volume-up' : 'i-carbon-volume-mute'" :aria-label="t(sound.on.value ? 'side.screen.mute' : 'side.screen.hear')" :title="t(sound.on.value ? 'side.screen.mute' : 'side.screen.hear')" :aria-pressed="sound.on.value" data-action="sound" @click="hear" />
      <KButton v-if="mine" size="sm" variant="primary" data-action="give-back" @click="send({ type: 'give_back' })">{{ t("side.screen.giveBack") }}</KButton>
      <KButton v-else-if="seen && name && !typing" size="sm" :variant="atWork ? 'primary' : undefined" data-action="take" @click="take">{{ t("side.screen.take") }}</KButton>
    </div>
    <div v-if="seen && screen.window && $slots.window" class="shrink-0 px-3 py-1 border-b kt-v2-line"><slot name="window" :window="screen.window" /></div>
    <div v-if="mine" class="shrink-0 flex items-center gap-2 px-3 py-1.5 kt-text-caption bg-amber/10 text-amber-shadow dark:text-amber-light" role="status" data-test="screen-held">
      <span class="flex-1 min-w-0">{{ heldText }}</span>
      <KButton v-if="screen.returns_in != null" size="sm" data-action="keep" @click="send({ type: 'keep' })">{{ t("side.screen.keep") }}</KButton>
    </div>
    <PageBar v-if="screen?.running && screen.tabs && !typing" :address-first="addressFirst" :tabs="screen.tabs" :front="screen.tab" :usable="usable" @step="input" />
    <p v-if="missed || (seen && error)" class="shrink-0 m-0 px-3 py-1.5 kt-text-caption break-words bg-coral/10 text-coral-shadow dark:text-coral-light" role="alert" data-test="screen-missed">{{ missed ? t(`side.screen.${missed}`) : failed }}</p>
    <div v-if="saved" class="shrink-0 flex items-center gap-2 px-3 py-1 kt-text-caption text-warm-600 dark:text-warm-300 border-b kt-v2-line" role="status" data-test="screen-saved">
      <span class="i-carbon-download shrink-0" />
      <span class="flex-1 min-w-0 break-words"
        >{{ t(saved.path ? "side.screen.page.saved" : "side.screen.page.notSaved", saved) }}<span v-if="!saved.path && saved.reason" class="text-warm-500"> {{ saved.reason }}</span></span
      >
      <KButton v-if="saved.path && openFile" size="sm" data-action="open-saved" @click="openFile({ path: saved.path })">{{ t("side.screen.page.savedOpen") }}</KButton>
      <KButton size="sm" variant="ghost" icon="i-carbon-close" :aria-label="t('side.screen.page.savedOk')" data-action="saved-ok" @click="saved = null" />
    </div>
    <p v-if="readable" class="shrink-0 m-0 px-3 py-1.5 kt-text-caption bg-amber/10 text-amber-shadow dark:text-amber-light" role="status" data-test="screen-open-line">{{ t("side.screen.page.openLine") }}</p>
    <template v-if="seen">
      <p v-for="card in cards" :key="card.program" class="shrink-0 m-0 px-3 py-1.5 kt-text-caption bg-amber/10 text-amber-shadow dark:text-amber-light" role="status" data-test="screen-card">{{ t("side.screen.card", card) }}</p>
      <p v-if="aboutSound" class="shrink-0 m-0 px-3 py-1.5 kt-text-caption text-warm-500" role="status" data-test="screen-sound">{{ aboutSound }}</p>
      <p v-if="screen.slow" class="shrink-0 m-0 px-3 py-1.5 kt-text-caption text-warm-500" role="status" data-test="screen-slow">{{ t("side.screen.slow") }}</p>
    </template>
    <ScreenView v-if="seen" ref="viewEl" :live="live" :size="screen.size" :usable="usable" :held="held" :touched="screen.place === 'android'" :name="t('side.screen.title')" :label="t('side.screen.keyboard')" @step="input" @fit="fit" @typing="typing = $event">
      <PageAsks :dialog="screen.dialog" :field="screen.field" :files="screen.files" :handing="handing" :usable="usable" @step="input" @hand="hand" />
      <template v-if="isCompact && !typing" #below>
        <div class="flex items-center gap-3">
          <div class="flex-1 min-w-0">
            <p v-if="atWork" class="m-0 pt-2 kt-text-body text-warm-800 dark:text-warm-100" data-test="screen-doing">{{ doingText }}</p>
            <p v-if="before" class="m-0 pt-1 truncate kt-text-caption text-warm-500" data-test="screen-before">{{ before }}</p>
          </div>
        </div>
      </template>
      <Transition name="kt-screen-take">
        <div v-if="atWork && !isCompact" class="absolute bottom-4 left-1/2 -translate-x-1/2 max-w-[90%] flex items-center gap-2.5 kt-text-caption text-warm-700 dark:text-warm-200 kt-v2-float kt-v2-edge rounded-lg border shadow-md px-3 py-1.5" data-test="screen-busy">
          <span class="min-w-0 truncate">{{ doingText }}</span>
        </div>
      </Transition>
    </ScreenView>
    <div v-else-if="then" class="flex-1 min-h-0 flex flex-col">
      <div class="shrink-0 flex items-center gap-2 px-3 py-1.5 kt-text-caption text-warm-500" role="status" data-test="screen-then">
        <span class="flex-1 min-w-0">{{ t("side.screen.then") }}</span>
        <KButton v-if="link === 'open'" size="sm" data-action="start" @click="start">{{ t("side.screen.start") }}</KButton>
      </div>
      <div class="flex-1 min-h-0 flex items-start justify-center p-2 bg-[var(--kg-code)]"><img :src="kept" :alt="t('side.screen.then')" class="max-w-full max-h-full object-contain rounded-sm ring-1 ring-warm-300 dark:ring-warm-700" /></div>
    </div>
    <div v-else class="flex-1 flex flex-col items-center justify-center gap-3 px-6 text-center kt-text-caption text-warm-500">
      <span class="i-carbon-screen text-2xl text-warm-400" />
      <p class="m-0 max-w-72" data-test="screen-said">{{ said }}</p>
      <p v-if="error" class="m-0 max-w-96 break-words text-coral" role="alert">{{ failed }}</p>
      <div v-if="!blocked" class="flex flex-wrap justify-center gap-2">
        <KButton v-if="link === 'open' && !screen?.running && !starting" size="sm" data-action="start" @click="start">{{ t("side.screen.start") }}</KButton>
        <slot name="ways" />
        <KButton v-if="link === 'none' || link === 'closed'" size="sm" icon="i-carbon-renew" data-action="again" @click="stream.connect">{{ t("side.screen.again") }}</KButton>
      </div>
    </div>
    <p v-if="seen && before && !isCompact" class="shrink-0 m-0 px-3 py-1 truncate border-t kt-v2-line kt-text-caption text-warm-500" :title="before" data-test="screen-before">{{ before }}</p>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import { useFileLinks } from "@/features/chat/markdown/fileLinks"
import { useV2T } from "@/features/session/model/v2Strings"
import PageAsks from "@/features/session/side/screen/PageAsks.vue"
import PageBar from "@/features/session/side/screen/PageBar.vue"
import ScreenView from "@/features/session/side/screen/ScreenView.vue"
import { isOpenLine } from "@/features/session/side/screen/openLine"
import { stepText } from "@/features/session/side/screen/stepWords"
import { useDensity } from "@/platform/device/useDensity"

const BESIDE_THE_USER = new Set(["windows.background", "macos.background"])
/** Only the user can open it again, as Windows asks for a password. */
const SEAT_CLOSED = /^the second Windows seat is not /

/**
 * One screen, live: a desktop or a browser of the creature `name`, which `stream`
 * (`useScreenStream`) brings. One that does not run starts when it is shown first. Mouse and
 * keyboard on the picture work at once; while the creature is in the middle of a list of steps, the
 * user takes over first. The button for it is always there, whether the creature works or rests;
 * `working` says that it is in a turn here, also between two lists.
 * `blocked` says why there is nothing to show, `place` which screen is meant before it is there. A
 * screen opened from a card of an earlier turn shows its `kept` picture and starts nothing, unless
 * it runs; "" when there is none. On a small display the words about the creature stand under the
 * picture. `addressFirst`: an empty browser waits for an address. Slots: `head` at the start of the
 * top line, `window` a line about the window of the user's desktop the creature works in, `ways`
 * beside the buttons that try again.
 */
const props = defineProps({
  stream: { type: Object, required: true },
  name: { type: String, default: "" },
  place: { type: String, default: "" },
  working: { type: Boolean, default: false },
  addressFirst: { type: Boolean, default: false },
  blocked: { type: String, default: "" },
  kept: { type: String, default: null },
})

const t = useV2T()
const { isCompact } = useDensity()
const viewEl = ref(null)
/** The keyboard on the screen types into the picture, which then needs all the room. */
const typing = ref(false)
const { link, screen, picture, seen, error, missed, handing, sound, send, hand, fit } = props.stream
const live = { picture }

const held = computed(() => screen.value?.holder === "user")
const usable = computed(() => held.value || !screen.value?.doing)
const atWork = computed(() => !held.value && Boolean(screen.value?.doing || props.working))
/** What the user used in passing goes back by itself; it is named only when the creature waits for it. */
const mine = computed(() => held.value && (!screen.value.in_passing || screen.value.waiting))
const heldText = computed(() => {
  const { waiting, returns_in: seconds } = screen.value
  const now = t(waiting ? "side.screen.heldWaiting" : "side.screen.held", { name: props.name })
  return seconds == null ? now : `${now} ${t("side.screen.returns", { n: seconds })}`
})

const failed = computed(() => (SEAT_CLOSED.test(error.value) ? t("side.screen.seatClosed") : error.value))
/** Programs that draw on a slower graphics card than this computer has. */
const cards = computed(() => (screen.value?.cards || []).map((card) => ({ ...card, program: card.program.replace(/\.exe$/i, "") })))

/** The user pressed the button of a screen that has no sound. */
const inVain = ref(false)
watch(props.stream.path, () => (inVain.value = false))
function hear() {
  if (screen.value.deaf) inVain.value = !inVain.value
  else if (sound.on.value) sound.mute()
  else sound.hear()
}
/** Why nothing is heard, or that it plays twice: programs beside those of the user have no output of their own. */
const aboutSound = computed(() => {
  const { deaf, place } = screen.value
  if (deaf) return inVain.value ? t(`side.screen.deaf.${deaf}`) : ""
  return sound.on.value && BESIDE_THE_USER.has(place) ? t("side.screen.soundTwice") : ""
})

const inWords = (step) => stepText(step, screen.value?.place, t)
const doingText = computed(() => {
  const what = inWords(screen.value.step)
  return what ? t("side.screen.doing", { name: props.name, what }) : t("side.screen.working", { name: props.name })
})
const before = computed(() => {
  const words = (screen.value?.past || []).map(inWords).filter(Boolean)
  if (!words.length) return ""
  const what = words.join(" · ")
  return props.name ? t("side.screen.beforeOf", { name: props.name, what }) : t("side.screen.before", { what })
})

const openFile = useFileLinks()
/** The download that ended while this is open, until the user closes the line. */
const saved = ref(null)
let lastSaved = null
watch(props.stream.path, () => (saved.value = lastSaved = null), { flush: "sync" })
watch(screen, (now) => {
  if (!now?.tabs) return
  const id = now.saved?.id || 0
  if (lastSaved !== null && id > lastSaved) saved.value = now.saved
  lastSaved = id
})
const readable = computed(() => screen.value?.field?.kind === "password" && isOpenLine())

const input = (step) => send({ type: "input", step })
function take() {
  send({ type: "take" })
  if (!isCompact.value) viewEl.value?.focus()
}

const starting = ref(false)
function start() {
  starting.value = true
  error.value = ""
  send({ type: "start" })
}
/** A screen that ended while it was shown waits for the user instead. */
let begun = false
watch(props.stream.path, () => (begun = false), { flush: "sync" })
watch(screen, (now) => {
  if (!now || begun) return
  begun = true
  if (!now.running && !now.error && props.kept === null) start()
})
watch([screen, link], () => {
  if (screen.value?.running || screen.value?.error || link.value !== "open") starting.value = false
})

const then = computed(() => {
  if (!props.kept || starting.value || error.value) return false
  return !!props.blocked || link.value === "none" || link.value === "closed" || screen.value?.running === false
})
const said = computed(() => {
  if (props.blocked) return props.blocked
  if (link.value === "none") return t("side.screen.none")
  if (link.value === "closed") return t("side.screen.closed")
  const browser = (screen.value?.place || props.place) === "browser"
  if (starting.value || (screen.value?.running && !error.value)) return t(browser ? "side.screen.browserStarting" : "side.screen.starting")
  if (link.value !== "open") return t("side.screen.connecting")
  return t(browser ? "side.screen.browserOff" : "side.screen.off")
})
</script>

<style scoped>
/* A list that is over in a moment shows nothing. */
.kt-screen-take-enter-active {
  transition: opacity 0.15s ease 0.25s;
}
.kt-screen-take-enter-from {
  opacity: 0;
}
</style>
