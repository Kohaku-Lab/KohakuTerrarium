<template>
  <div class="contents" :inert="!!auth.gate"><slot /></div>
  <GateCard v-if="auth.gate" :key="hosts.activeHostId || ''" />
</template>

<script setup>
import { onBeforeUnmount, onMounted, watch } from "vue"

import { forgetTabs, leaveTabs } from "@/state/tabs/keptTabs"
import { useAuthStore } from "@/platform/hosts/auth"
import { HOSTS_KEY, useHostsStore } from "@/platform/hosts/hosts"
import { keepLastAccount, lastAccountOf } from "@/platform/hosts/lastAccount"
import { lazyView } from "@/platform/pageVersion/lazyView"
import { SERVER_BACK } from "@/platform/pageVersion/pageVersion"
import { reloadPage } from "@/platform/pageVersion/reloadPage"
import { reloadAnyway } from "@/platform/pageVersion/unsavedWork"
import { dropUnsentPrefs, forgetLook } from "@/platform/prefs/uiPrefs"
import { forgetUnsentWork, forgottenElsewhere } from "@/platform/prefs/unsentWork"

/**
 * Covers the page while its server wants a token or a login first, or while
 * the server chosen on this device cannot be used. It asks the server at the
 * start and after each time without it. Everything on the page belongs to one server and one account: when
 * another one is chosen or signs in, the page begins again. A window that
 * `follows` another one takes its server and account from there.
 */
const props = defineProps({ follows: { type: Boolean, default: false } })
const GateCard = lazyView(() => import("@/features/accounts/auth/GateCard.vue"))

const SAME_ORIGIN = "_same_origin"

const auth = useAuthStore()
const hosts = useHostsStore()

if (!props.follows) hosts.stay()
if (!auth.ready) auth.check()
watch(
  () => hosts.activeHostId,
  () => {
    auth.check()
    if (props.follows) return
    dropUnsentPrefs()
    leaveTabs()
    reloadPage()
  },
)

/** Who used this server here last; somebody else does not find that one's tabs, drafts and look. */
let account = null
watch(
  () => auth.currentUser?.id,
  (id) => {
    if (id == null || props.follows) return
    const now = String(id)
    const before = account || lastAccountOf(hosts.activeHostId)
    account = now
    keepLastAccount(hosts.activeHostId, now)
    if (!before || before === now) return
    dropUnsentPrefs()
    forgetLook()
    forgetTabs()
    forgetUnsentWork(hosts.activeHostId)
    reloadPage()
  },
  { immediate: true },
)

/** Views that had nothing from this server until now load again once it opens. */
let untouched = false
watch(
  () => [hosts.activeHostId || SAME_ORIGIN, auth.gate],
  ([host, gate], [hostBefore, gateBefore] = []) => {
    const same = host === hostBefore
    if (gate && !(same && gateBefore)) untouched = !auth.openedByHost[host]
    else if (!gate && gateBefore && same && untouched) reloadPage()
  },
  { immediate: true },
)

/** Another page logged out here, or saved the token this one waits for. */
function onStorage(event) {
  if (forgottenElsewhere(event, hosts.activeHostId)) {
    if (!props.follows) reloadAnyway()
    return
  }
  if (auth.gate !== "token" || event.key !== HOSTS_KEY) return
  hosts.reloadFromStorage()
  if (hosts.loginHost.token) auth.check()
}
/** Accounts may have been turned on or off, or the rights of this one changed, meanwhile. */
const onServerBack = () => auth.check()
onMounted(() => {
  window.addEventListener("storage", onStorage)
  window.addEventListener(SERVER_BACK, onServerBack)
})
onBeforeUnmount(() => {
  window.removeEventListener("storage", onStorage)
  window.removeEventListener(SERVER_BACK, onServerBack)
})
</script>
