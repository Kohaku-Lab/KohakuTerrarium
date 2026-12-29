<template>
  <AppSheet :title="title" :depth="depth" body-class="px-4 py-4 sm:min-h-[23rem]" test-id="hosts" @close="$emit('close')" @back="show('list')">
    <HostList v-if="page === 'list'" :answers="answers" @use="use" @edit="(host) => show('edit', host)" @add="show('add')" />
    <ToComputer v-else-if="page === 'add' && app && !link" :first="first === 'scan' ? 'scan' : ''" @link="link = $event" />
    <AddHost v-else-if="page === 'add'" :key="link" :link="link" @saved="saved" />
    <EditHost v-else :id="edited" :answer="answers[edited || '']" @changed="ask(edited)" @removed="show('list')" />
  </AppSheet>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import AddHost from "@/features/accounts/hosts/add/AddHost.vue"
import { PHONE } from "@/features/accounts/hosts/places/phoneHost"
import ToComputer from "@/features/accounts/hosts/places/ToComputer.vue"
import EditHost from "@/features/accounts/hosts/edit/EditHost.vue"
import { useHostWords } from "@/features/accounts/hosts/hostWords"
import HostList from "@/features/accounts/hosts/list/HostList.vue"
import { useHostAnswers } from "@/features/accounts/hosts/useHostAnswers"
import { useConnectIntent } from "@/features/accounts/hosts/useConnectIntent"
import { settleDeletions } from "@/state/attention/deleteWithUndo"
import { inPhoneApp, onThisPhone, openComputer, openThisPhone } from "@/platform/device/phoneApp"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The servers this device knows: choose one, add one, change its logins. A link from outside opens the adding page.
 * In the app of a phone these are the phone and the computers, each shown at its own page.
 */
const props = defineProps({
  /** The page it opens on: `list`, `add`, or `scan` for the camera of that one. */
  first: { type: String, default: "list" },
})
const emit = defineEmits(["close"])

// A server that does not answer keeps nobody.
const SETTLE_MS = 1500

const { t } = useI18n()
const { hostName } = useHostWords()
const hosts = useHostsStore()
const { answers, ask } = useHostAnswers()
const { pendingUri, consume } = useConnectIntent()

const app = inPhoneApp()
const page = ref(props.first === "scan" ? "add" : props.first)
const edited = ref(null)
const link = ref("")
const depth = computed(() => (page.value === "list" ? 1 : 2))
const editedHost = computed(() => (edited.value === null ? hosts.pageHost : hosts.hosts.find((h) => h.id === edited.value)))
const title = computed(() => {
  if (page.value === "add") return t(app && !link.value ? "appPlace.computer" : "hosts.add.title")
  return page.value === "edit" && editedHost.value ? hostName(editedHost.value) : t(app ? "appPlace.list" : "hosts.title")
})

function show(next, host = null) {
  // The way to another computer begins at the phone, which keeps them.
  if (next === "add" && app && !onThisPhone()) return openThisPhone("add")
  page.value = next
  edited.value = next === "edit" ? host.id : null
  if (next !== "add") link.value = ""
}

/** Go to another server, which loads the page again; what was just deleted here is deleted before. */
async function goTo(id) {
  emit("close")
  if (id !== hosts.activeHostId) await Promise.race([settleDeletions(), new Promise((done) => setTimeout(done, SETTLE_MS))])
  const host = hosts.hosts.find((one) => one.id === id)
  if (id === PHONE) openThisPhone()
  else if (host?.ownPage) openComputer(host)
  else hosts.setActive(id)
}
const use = (host) => goTo(host.id)
const saved = goTo

watch(
  pendingUri,
  (uri) => {
    if (!uri) return
    link.value = uri
    page.value = "add"
    consume()
  },
  { immediate: true },
)
</script>
