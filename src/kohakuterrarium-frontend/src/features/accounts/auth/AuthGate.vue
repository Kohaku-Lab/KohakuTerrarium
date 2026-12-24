<template>
  <div class="contents" :inert="!!auth.gate"><slot /></div>
  <GateCard v-if="auth.gate" :key="hosts.activeHostId || ''" />
</template>

<script setup>
import { onBeforeUnmount, onMounted, watch } from "vue"

import { useAuthStore } from "@/platform/hosts/auth"
import { HOSTS_KEY, useHostsStore } from "@/platform/hosts/hosts"
import { lazyView } from "@/platform/pageVersion/lazyView"
import { reloadPage } from "@/platform/pageVersion/reloadPage"

/**
 * Covers the page while its server wants a token or a login first, or while
 * the server chosen on this device cannot be used. It asks the server at the
 * start and when another one is chosen.
 */
const GateCard = lazyView(() => import("@/features/accounts/auth/GateCard.vue"))

const SAME_ORIGIN = "_same_origin"

const auth = useAuthStore()
const hosts = useHostsStore()

if (!auth.ready) auth.check()
watch(
  () => hosts.activeHostId,
  () => auth.check(),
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

/** Another window saved the token this one waits for. */
function onStorage(event) {
  if (auth.gate !== "token" || event.key !== HOSTS_KEY) return
  hosts.reloadFromStorage()
  if (hosts.loginHost.token) auth.check()
}
onMounted(() => window.addEventListener("storage", onStorage))
onBeforeUnmount(() => window.removeEventListener("storage", onStorage))
</script>
