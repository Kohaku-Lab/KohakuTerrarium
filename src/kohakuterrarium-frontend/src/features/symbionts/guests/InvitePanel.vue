<template>
  <div class="flex flex-col gap-4 kt-text-body text-warm-700 dark:text-warm-200" data-test="invite-panel">
    <p class="text-warm-500 leading-relaxed" data-test="invite-intro">{{ t(sessionId ? "guests.intro" : "symbionts.intro") }}</p>

    <fieldset v-if="kinds.length > 1" class="flex flex-col gap-1.5 border-none p-0 m-0 min-w-0">
      <legend class="pb-1 font-medium text-warm-600 dark:text-warm-300">{{ t("guests.rights") }}</legend>
      <label v-for="kind in kinds" :key="kind.id" class="flex items-start gap-2.5 px-3 py-2 rounded-lg border border-solid cursor-pointer" :class="picked === kind.id ? 'border-iolite/60 bg-iolite/8' : 'border-warm-200 dark:border-warm-700'">
        <input v-model="picked" type="radio" :name="radioName" :value="kind.id" class="mt-0.5 accent-iolite" :data-test="`invite-${kind.id}`" />
        <span class="min-w-0">
          <span class="flex items-center gap-1 kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t(kind.text) }}<span v-if="kind.id === 'privileged'" class="i-carbon-security text-iolite" /></span>
          <span class="block kt-text-caption text-warm-500 leading-snug">{{ t(`${kind.text}.hint`) }}</span>
        </span>
      </label>
    </fieldset>

    <button type="button" class="self-start kt-text-body max-sm:min-h-11" :class="made || joined ? 'text-iolite dark:text-iolite-light hover:underline' : 'btn-primary px-3 py-1.5'" :disabled="busy || !picked" data-test="invite-create" data-control="agent.invite" @click="invite">{{ t(made || joined ? "guests.again" : "guests.create") }}</button>
    <p v-if="error" class="text-coral" role="alert">{{ error }}</p>
    <section v-if="joined" class="flex items-center gap-3 rounded-lg border border-solid border-aquamarine/40 px-3 py-2" role="status" data-test="invite-joined">
      <GuestMark />
      <p class="flex-1 min-w-0 truncate">{{ t("guests.joined", { name: joined.name }) }}</p>
      <button type="button" class="btn-primary shrink-0 px-3 py-1.5 max-sm:min-h-11" data-test="invite-talk" @click="show(joined)">{{ t("guests.talk") }}</button>
    </section>

    <section v-if="made" class="flex flex-col gap-2 rounded-lg border border-solid border-iolite/40 p-3" data-test="invite-made">
      <div class="flex items-start gap-3">
        <p class="flex-1 min-w-0">{{ t("guests.give") }}</p>
        <button type="button" class="btn-primary shrink-0 flex items-center gap-1.5 kt-text-body px-3 py-1.5 max-sm:min-h-11" data-test="invite-copy" @click="copy"><span :class="copied ? 'i-carbon-checkmark' : 'i-carbon-copy'" />{{ t(copied ? "guests.copied" : "guests.copy") }}</button>
      </div>
      <p class="kt-text-caption text-warm-500">
        {{ t("guests.once", { time: expires }) }}<template v-if="isLoopback(address)">{{ " " + t("guests.thisComputer") }}</template>
      </p>
      <pre class="m-0 whitespace-pre-wrap break-words select-all rounded-md bg-warm-100 dark:bg-warm-800 px-2.5 py-2 font-mono kt-text-code leading-relaxed" data-test="invite-text">{{ made.text.trim() }}</pre>
    </section>

    <section v-if="invited.length || openInvitations" class="flex flex-col gap-1" data-test="invite-list">
      <h4 class="font-medium text-warm-600 dark:text-warm-300">{{ t("guests.list") }}</h4>
      <div v-for="guest in invited" :key="guest.id" class="flex items-center gap-2 min-h-8 max-sm:min-h-11">
        <GuestMark />
        <span class="truncate kt-text-body text-warm-800 dark:text-warm-100">{{ guest.name }}</span>
        <span v-if="guest.privileged" class="i-carbon-security text-iolite shrink-0" :title="t('guests.privileged')" />
        <span class="shrink-0 text-warm-500">{{ t(guest.left ? "symbionts.left" : guest.here ? "guests.here" : "guests.away") }}</span>
        <span class="flex-1" />
        <button v-if="wholeKt || guest.here" type="button" class="shrink-0 text-iolite dark:text-iolite-light hover:underline max-sm:min-h-11 max-sm:px-2" :data-test="`invite-open-${guest.name}`" @click="show(guest)">{{ t("symbionts.open") }}</button>
        <button v-if="!guest.left" type="button" class="shrink-0 text-coral hover:underline max-sm:min-h-11 max-sm:px-2" :disabled="busy" :data-test="`invite-remove-${guest.name}`" @click="remove(guest)">{{ t("guests.remove") }}</button>
      </div>
      <p v-if="openInvitations" class="text-warm-500">{{ t("guests.unused", { n: openInvitations }) }}</p>
    </section>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, useId, watch } from "vue"

import GuestMark from "@/design/marks/GuestMark.vue"
import { symbiontsAPI } from "@/features/symbionts/api"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { copyText } from "@/platform/clipboard/clipboard"
import { useHostsStore } from "@/platform/hosts/hosts"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { useTabsStore } from "@/state/tabs/tabs"
import { guestsAPI, isLoopback } from "@/features/symbionts/guests/guestsApi"
import { useI18n } from "@/platform/i18n/i18n"
import { CLOCK, dateText } from "@/platform/time/dateText"

/**
 * Invite an agent outside KT (a Symbiont) into the session `sessionId`, or to
 * manage the whole KT, the only choice without a session: get the text to give
 * to it, and see who was invited. Emits `changed` when somebody joined or was
 * taken out, `opened` when the page of one is shown, `talk` with a guest of the
 * session whose conversation is wanted, and `removed` with one that was taken out.
 */
const props = defineProps({ sessionId: { type: String, default: null } })
const emit = defineEmits(["changed", "opened", "talk", "removed"])

const KINDS = [
  { id: "normal", text: "guests.normal" },
  { id: "privileged", text: "guests.privileged" },
]
const WHOLE_KT = { id: "whole-kt", text: "symbionts.kind" }
// The list is read again this often while the panel is open, to show who joined.
const LOOKS_EVERY = 3000

const { t } = useI18n()
const hosts = useHostsStore()
const radioName = useId()
const tabs = useTabsStore()
const kinds = computed(() => [...(props.sessionId ? KINDS : []), WHOLE_KT])
const picked = ref(kinds.value[0].id)
const wholeKt = computed(() => picked.value === WHOLE_KT.id)
const busy = ref(false)
const error = ref("")
const made = ref(null)
// Who came with the invitation made here.
const joined = ref(null)
const copied = ref(false)
const guests = ref([])
const symbionts = useSymbiontsStore()
const invited = computed(() => guests.value.filter((guest) => !symbionts.forgotten.includes(guest.id)))
const openInvitations = ref(0)

const address = computed(() => hosts.activeBaseURL || pageOrigin())
const expires = computed(() => dateText(new Date((made.value?.expires_at || 0) * 1000), CLOCK))

const errorText = (err) => err?.response?.data?.detail || err?.message || String(err)

// Where the invitation leads: a session's id, or "" for the whole KT.
const target = computed(() => (wholeKt.value ? "" : props.sessionId))

async function listed(place) {
  if (place) {
    const { guests: rows, invitations } = await guestsAPI.list(place)
    return { rows: rows.map((g) => ({ ...g, id: g.guest_id })), invitations }
  }
  const { symbionts: rows, invitations } = await symbiontsAPI.list()
  return { rows, invitations }
}

async function refresh() {
  const place = target.value
  const { rows, invitations } = await listed(place)
  if (place !== target.value) return
  const who = (all) => all.map((g) => `${g.id}:${g.here}`).join()
  const before = who(guests.value)
  guests.value = rows
  openInvitations.value = invitations.length
  if (made.value && !invitations.some((i) => i.guest_id === made.value.guest_id)) {
    joined.value = rows.find((row) => row.id === made.value.guest_id) || null
    made.value = null
  }
  if (joined.value && !rows.some((row) => row.id === joined.value.id && !row.left)) joined.value = null
  if (who(rows) !== before) emit("changed")
}

async function attempt(work) {
  if (busy.value) return
  busy.value = true
  error.value = ""
  try {
    await work()
    await refresh()
  } catch (err) {
    error.value = errorText(err)
  } finally {
    busy.value = false
  }
}

const invite = () =>
  attempt(async () => {
    const privileged = picked.value === "privileged"
    const at = address.value
    made.value = target.value ? await guestsAPI.invite(target.value, { privileged, at }) : await symbiontsAPI.invite({ at })
    copied.value = false
    joined.value = null
  })
const remove = (guest) =>
  attempt(async () => {
    if (!target.value) return symbiontsAPI.end(guest.id)
    await guestsAPI.remove(target.value, guest.id)
    emit("removed", guest)
  })

function show(guest) {
  if (!wholeKt.value) return emit("talk", guest)
  tabs.openTab({ kind: "symbiont", id: `symbiont:${guest.id}`, name: guest.name })
  emit("opened")
}

async function copy() {
  try {
    await copyText(made.value.text)
    copied.value = true
  } catch {
    error.value = t("guests.copyFailed")
  }
}

let timer = 0
let open = true
async function look() {
  if (!document.hidden) await refresh().catch(() => {})
  if (open) timer = window.setTimeout(look, LOOKS_EVERY)
}
onMounted(look)
onBeforeUnmount(() => {
  open = false
  window.clearTimeout(timer)
})
watch(
  () => props.sessionId,
  () => {
    if (!kinds.value.some((kind) => kind.id === picked.value)) picked.value = kinds.value[0].id
  },
)
watch(target, () => {
  made.value = null
  joined.value = null
  guests.value = []
  openInvitations.value = 0
  refresh().catch(() => {})
})
</script>
