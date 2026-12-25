<template>
  <button v-if="told" ref="button" type="button" class="kt-asking min-h-7 px-2 rounded-lg shrink-0 flex items-center gap-1.5 kt-text-caption" :title="about" :aria-label="`${t('asking.title', { name })}: ${about}`" aria-haspopup="menu" :aria-expanded="!!anchor" data-test="composer-asking" :data-asks="told.asks" @click="open">
    <span class="shrink-0" :class="told.asks ? 'i-carbon-chat' : 'i-carbon-play-outline'" aria-hidden="true" />
    <span class="kt-asking-word whitespace-nowrap">{{ t(told.asks ? "asking.first" : "asking.ahead") }}</span>
  </button>
  <Teleport v-if="anchor && told" to="body">
    <div ref="backdropEl" class="fixed inset-0 z-[3000]" @pointerdown.self="anchor = null" @contextmenu.prevent.self="anchor = null">
      <div ref="menuEl" class="kt-tap absolute w-80 max-w-[calc(100vw-16px)] rounded-lg border border-solid border-warm-200 dark:border-warm-700 bg-white dark:bg-warm-900 shadow-xl p-1.5" role="menu" :aria-label="t('asking.title', { name })" data-test="asking-menu">
        <p class="m-0 px-2 pt-1 kt-text-body font-medium text-warm-800 dark:text-warm-100 break-words">{{ t("asking.title", { name }) }}</p>
        <AskingChoices menu :name="name" :told="told" :busy="busy" :error="error" @choose="pick" />
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, ref } from "vue"

import { buttonMenuAnchor, useFloatingMenu } from "@/design/menu/useFloatingMenu"
import AskingChoices from "@/features/session/asking/AskingChoices.vue"
import { useAsking } from "@/features/session/model/asking/useAsking"
import { creatureOfTab } from "@/features/session/model/creatures"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"

/** Beside the model of the open conversation: whether its creature asks before it changes something. A click offers to change that; nothing shows for a creature that cannot ask. */
const props = defineProps({ tabKey: { type: String, default: null } })

const t = useV2T()
const session = useSessionV2()
const name = computed(() => creatureOfTab(session.instance.value, props.tabKey, session.chat._rootSourceName)?.name || "")
const { told, busy, error, load, choose } = useAsking(session, () => name.value)
const about = computed(() => [t(told.value.asks ? "asking.first" : "asking.ahead"), t({ here: "asking.whoseHere", settings: "asking.whoseSettings", start: "asking.whoseStart" }[told.value.whose])].join(" · "))

const anchor = ref(null)
const backdropEl = ref(null)
const menuEl = ref(null)
useFloatingMenu({ backdropEl, menuEl, anchor: () => anchor.value, onClose: () => (anchor.value = null) })

function open(event) {
  anchor.value = buttonMenuAnchor(event, { align: "start" })
  load()
}

async function pick(choice) {
  if (await choose(choice)) anchor.value = null
}
</script>

<style scoped>
.kt-asking {
  color: var(--kc-idle);
}
.kt-asking:hover {
  color: var(--kc-text);
}
@container (max-width: 34rem) {
  .kt-asking-word {
    display: none;
  }
}
</style>
