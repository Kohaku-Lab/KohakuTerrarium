<template>
  <div ref="cardEl" class="kt-v2 kt-v2-canvas fixed inset-0 z-[1900] overflow-y-auto flex kt-safe [--kt-safe-pad:1rem]" role="dialog" aria-modal="true" :aria-label="title" :data-test="`gate-${kind}`">
    <section class="kt-tap m-auto max-sm:mt-[6vh] w-full max-w-[26rem] flex flex-col gap-5">
      <header class="flex flex-col items-center gap-3 text-center">
        <span class="w-12 h-12 rounded-2xl flex items-center justify-center bg-iolite/12 text-iolite dark:text-iolite-light"><span :class="ICONS[kind] || 'i-carbon-warning-alt'" class="text-2xl" /></span>
        <h1 class="m-0 kt-text-title leading-6 font-semibold text-warm-800 dark:text-warm-100 text-balance break-words">{{ title }}</h1>
        <p class="m-0 kt-text-caption text-warm-500 break-all" data-test="gate-address">{{ address }}</p>
      </header>

      <div class="kt-v2-float kt-v2-edge rounded-2xl border p-5">
        <div v-if="isLeaving" class="flex justify-center py-6" data-test="gate-leaving"><span class="i-carbon-circle-dash animate-spin kt-text-title text-warm-500" /></div>
        <TokenField v-else-if="kind === 'token'" :label="t('hosts.token.label')" :hint="t('hosts.token.where')" :command="TOKEN_COMMAND" :own-home="!!auth.capabilities.own_home" :action="t('hosts.token.open')" :test="tryToken" test-id="gate-token" />
        <PageCode v-else-if="kind === 'page'" :url="hosts.loginHost.url" @allowed="allowed" />
        <LoginPane v-else-if="kind === 'login'" v-model:registering="registering" />
        <div v-else class="flex flex-col gap-4">
          <p :class="HINT">{{ hostProblem({ status: kind }) }}</p>
          <button type="button" :class="PRIMARY" :disabled="asking" data-test="gate-again" @click="again"><span v-if="asking" class="i-carbon-circle-dash animate-spin" />{{ t("hosts.gate.again") }}</button>
        </div>
      </div>

      <footer class="flex flex-wrap items-center justify-center gap-x-5">
        <button v-if="!hosts.isSameOrigin" type="button" :class="LINK" data-test="gate-home" @click="hosts.setActive(null)">{{ t("hosts.gate.home", { name: hostName(hosts.pageHost) }) }}</button>
        <button type="button" :class="LINK" data-test="gate-hosts" @click="openHosts">{{ t("hosts.gate.other") }}</button>
      </footer>
    </section>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import { useTopEdge } from "@/design/dom/useTopEdge"
import LoginPane from "@/features/accounts/auth/LoginPane.vue"
import { HINT, LINK, PRIMARY, TOKEN_COMMAND } from "@/features/accounts/hosts/fields/styles"
import PageCode from "@/features/accounts/hosts/fields/PageCode.vue"
import TokenField from "@/features/accounts/hosts/fields/TokenField.vue"
import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { shownAddress } from "@/platform/hosts/address"
import { useI18n } from "@/platform/i18n/i18n"
import { isLeaving } from "@/platform/navigation/touchHistory"

/** The one question between the page and its server. It goes away when the server says yes. */
const ICONS = { page: "i-carbon-connect", token: "i-carbon-password", login: "i-carbon-user-avatar", unreachable: "i-carbon-cloud-offline" }
const RETRY_MS = 5000

const { t } = useI18n()
const cardEl = ref(null)
useLayer(cardEl)
useTopEdge(cardEl)
const { hostName, hostProblem } = useHostWords()
const auth = useAuthStore()
const hosts = useHostsStore()

// The last question stays on the card while the page behind it takes over.
const kind = ref(auth.gate)
watch(
  () => auth.gate,
  (gate) => gate && (kind.value = gate),
)
const asking = ref(false)
const registering = ref(false)
const asks = computed(() => (kind.value === "login" && registering.value ? (auth.firstAdmin === "make" ? "firstAdmin" : "register") : kind.value))
const title = computed(() => {
  const name = hostName(hosts.loginHost)
  // The address below says which server it is, as long as that has not told its name.
  if (asks.value === "login" && name === t("hosts.thisServer")) return t("hosts.login.submit")
  return t(`hosts.gate.${asks.value}`, { name })
})
const address = computed(() => shownAddress(hosts.loginHost.url))

const tryToken = async (token) => hostProblem(await auth.submitHostToken(token))

function allowed(pageKey) {
  hosts.updateHost(hosts.activeHostId, { pageKey })
  auth.check()
}
async function again() {
  asking.value = true
  await auth.check()
  asking.value = false
}
const openHosts = () => window.dispatchEvent(new Event("kt-open-host-picker"))

/** A server that starts or comes back opens by itself. */
let timer = 0
onMounted(() => {
  timer = setInterval(() => kind.value === "unreachable" && !asking.value && !document.hidden && auth.check(), RETRY_MS)
})
onBeforeUnmount(() => clearInterval(timer))
</script>
