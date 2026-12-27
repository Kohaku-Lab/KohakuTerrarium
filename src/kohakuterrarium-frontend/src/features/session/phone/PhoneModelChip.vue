<template>
  <button type="button" class="min-w-0 h-9 px-2 rounded-lg flex items-center gap-1 text-xs text-inherit active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="agent ? t('phone.modelFor', { name: agent }) : t('phone.modelTitle')" data-test="phone-model-chip" data-name-holder data-control="session.model" @click="ctx.openSheet('model', { agent })">
    <span class="i-carbon-chip shrink-0" />
    <span v-if="named" class="min-w-8 shrink-[9999] max-w-[6rem] max-[379px]:hidden truncate text-warm-700 dark:text-warm-200">{{ agent }}</span>
    <span v-if="named" class="shrink-0 max-[379px]:hidden text-warm-500">·</span>
    <ModelName v-if="agent && model" class="max-[259px]:hidden" :name="bareModelName(model)" />
    <span v-else class="min-w-0 max-[259px]:hidden truncate font-mono">{{ agent ? t("phone.noModel") : t("phone.pickModel") }}</span>
    <span class="i-carbon-chevron-down shrink-0 max-[259px]:hidden text-warm-400" />
  </button>
</template>

<script setup>
import { computed } from "vue"

import ModelName from "@/features/models/named/ModelName.vue"
import { creatureOfTab, modelOfCreature } from "@/features/session/model/phone/phoneModel"
import { bareModelName } from "@/features/session/settings/settingsModel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"

/** The phone composer's model chip: the model of the conversation `tabKey`, after its creature where the session has several; it opens the model sheet on that agent (on none in a channel). `bare` leaves the name of the creature to what stands beside it. */
const props = defineProps({ tabKey: { type: String, default: null }, bare: { type: Boolean, default: false } })

const ctx = useSessionV2()
const t = useV2T()
const agent = computed(() => creatureOfTab(ctx.instance.value, props.tabKey, ctx.chat._rootSourceName))
// The header says the name of a creature alone.
const named = computed(() => !props.bare && agent.value && (ctx.instance.value?.creatures || []).length > 1)
const model = computed(() => modelOfCreature(ctx.instance.value, ctx.chat, agent.value))
</script>
