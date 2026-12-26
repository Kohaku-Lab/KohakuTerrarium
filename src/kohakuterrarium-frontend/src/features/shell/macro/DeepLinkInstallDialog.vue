<template>
  <DeepLinkInstallWindow v-if="asked" :asked="asked" @close="asked = null" />
</template>

<script setup>
import { onBeforeUnmount, onMounted, shallowRef } from "vue"

import DialogFrame from "@/design/DialogFrame.vue"
import { DEEP_LINK_INSTALL_EVENT } from "@/features/shell/desktop/deepLink"
import { lazyView } from "@/platform/pageVersion/lazyView"

/** Opens the question of a `kt://install` link, whose code loads with the first link. */
const DeepLinkInstallWindow = lazyView(() => import("@/features/shell/macro/DeepLinkInstallWindow.vue"), { prefetch: false, frame: DialogFrame })

const asked = shallowRef(null)

function onInstallLink(event) {
  const spec = String(event.detail?.spec || "")
  if (spec) asked.value = { spec }
}

onMounted(() => window.addEventListener(DEEP_LINK_INSTALL_EVENT, onInstallLink))
onBeforeUnmount(() => window.removeEventListener(DEEP_LINK_INSTALL_EVENT, onInstallLink))
</script>
