<template>
  <div class="flex flex-col gap-4 text-xs text-warm-700 dark:text-warm-200" data-test="invite-panel">
    <p class="text-warm-500 leading-relaxed">{{ t("guests.intro") }}</p>

    <fieldset class="flex flex-col gap-1.5 border-none p-0 m-0 min-w-0">
      <legend class="pb-1 font-medium text-warm-600 dark:text-warm-300">{{ t("guests.rights") }}</legend>
      <label v-for="kind in KINDS" :key="kind.id" class="flex items-start gap-2.5 px-3 py-2 rounded-lg border border-solid cursor-pointer" :class="privileged === kind.value ? 'border-iolite/60 bg-iolite/8' : 'border-warm-200 dark:border-warm-700'">
        <input v-model="privileged" type="radio" :name="radioName" :value="kind.value" class="mt-0.5 accent-iolite" :data-test="`invite-${kind.id}`" />
        <span class="min-w-0">
          <span class="flex items-center gap-1 text-[13px] font-medium text-warm-800 dark:text-warm-100">{{ t(`guests.${kind.id}`) }}<span v-if="kind.value" class="i-carbon-security text-iolite" /></span>
          <span class="block text-[11px] text-warm-500 leading-snug">{{ t(`guests.${kind.id}.hint`) }}</span>
        </span>
      </label>
    </fieldset>

    <button type="button" class="btn-primary self-start text-xs px-3 py-1.5 max-sm:min-h-11" :disabled="busy || !sessionId" data-test="invite-create" @click="invite">{{ t(made ? "guests.again" : "guests.create") }}</button>
    <p v-if="error" class="text-coral" role="alert">{{ error }}</p>

    <section v-if="made" class="flex flex-col gap-2 rounded-lg border border-solid border-iolite/40 p-3" data-test="invite-made">
      <p>{{ t("guests.give") }}</p>
      <div v-for="line in shown" :key="line" class="flex items-center gap-2 rounded-md bg-warm-100 dark:bg-warm-800 px-2.5 py-2">
        <code class="flex-1 min-w-0 break-all select-all font-mono text-[12px]" data-test="invite-line">{{ line }}</code>
        <button type="button" class="shrink-0 w-6 h-6 max-sm:w-11 max-sm:h-11 rounded flex items-center justify-center text-warm-500 hover:text-iolite" :title="t('guests.copy')" :aria-label="t('guests.copy')" @click="copy(line)"><span :class="copied === line ? 'i-carbon-checkmark text-aquamarine' : 'i-carbon-copy'" /></button>
      </div>
      <button type="button" class="self-start text-iolite dark:text-iolite-light hover:underline max-sm:min-h-11" data-test="invite-python" @click="withoutKt = !withoutKt">{{ t(withoutKt ? "guests.withKt" : "guests.withoutKt") }}</button>
      <p class="text-[11px] text-warm-500">{{ t("guests.once", { time: expires }) }}</p>
    </section>

    <section v-if="guests.length || openInvitations" class="flex flex-col gap-1" data-test="invite-list">
      <h4 class="font-medium text-warm-600 dark:text-warm-300">{{ t("guests.list") }}</h4>
      <div v-for="guest in guests" :key="guest.guest_id" class="flex items-center gap-2 min-h-8 max-sm:min-h-11">
        <GuestMark />
        <span class="truncate text-[13px] text-warm-800 dark:text-warm-100">{{ guest.name }}</span>
        <span v-if="guest.privileged" class="i-carbon-security text-iolite shrink-0" :title="t('guests.privileged')" />
        <span class="shrink-0 text-warm-500">{{ t(guest.here ? "guests.here" : "guests.away") }}</span>
        <span class="flex-1" />
        <button type="button" class="shrink-0 text-coral hover:underline max-sm:min-h-11 max-sm:px-2" :disabled="busy" :data-test="`invite-remove-${guest.name}`" @click="remove(guest)">{{ t("guests.remove") }}</button>
      </div>
      <p v-if="openInvitations" class="text-warm-500">{{ t("guests.unused", { n: openInvitations }) }}</p>
    </section>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, useId, watch } from "vue"

import GuestMark from "@/components/common/GuestMark.vue"
import { copyText } from "@/public/chat/clipboard"
import { useHostsStore } from "@/stores/hosts"
import { guestsAPI, joinLines } from "@/utils/guestsApi"
import { useI18n } from "@/utils/i18n"

/**
 * Invite an agent outside KT (a Symbiont) into the session `sessionId`: pick
 * its rights, get the line to give to it, and see who was invited. Emits
 * `changed` when somebody joined or was taken out.
 */
const props = defineProps({ sessionId: { type: String, default: null } })
const emit = defineEmits(["changed"])

const KINDS = [
  { id: "normal", value: false },
  { id: "privileged", value: true },
]
// The list is read again this often while the panel is open, to show who joined.
const LOOKS_EVERY = 3000

const { t } = useI18n()
const hosts = useHostsStore()
const radioName = useId()
const privileged = ref(false)
const busy = ref(false)
const error = ref("")
const made = ref(null)
const withoutKt = ref(false)
const copied = ref("")
const guests = ref([])
const openInvitations = ref(0)

const lines = computed(() => (made.value ? joinLines(made.value.code, hosts.activeBaseURL || window.location.origin) : null))
const shown = computed(() => {
  if (!lines.value) return []
  return withoutKt.value ? [lines.value.fetch, lines.value.run] : [lines.value.join]
})
const expires = computed(() => new Date((made.value?.expires_at || 0) * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }))

const errorText = (err) => err?.response?.data?.detail || err?.message || String(err)

async function refresh() {
  const sid = props.sessionId
  if (!sid) return
  const listed = await guestsAPI.list(sid)
  if (sid !== props.sessionId) return
  const who = (rows) => rows.map((g) => `${g.guest_id}:${g.here}`).join()
  const before = who(guests.value)
  guests.value = listed.guests
  openInvitations.value = listed.invitations.length
  if (made.value && !listed.invitations.some((i) => i.guest_id === made.value.guest_id)) made.value = null
  if (who(listed.guests) !== before) emit("changed")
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
    made.value = await guestsAPI.invite(props.sessionId, { privileged: privileged.value })
    copied.value = ""
  })
const remove = (guest) => attempt(() => guestsAPI.remove(props.sessionId, guest.guest_id))

async function copy(line) {
  try {
    await copyText(line)
    copied.value = line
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
    made.value = null
    guests.value = []
    openInvitations.value = 0
    refresh().catch(() => {})
  },
)
</script>
