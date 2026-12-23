<template>
  <GemSetup v-if="!id" @made="made" />
  <GemPage v-else :key="id" :id="id" @gone="tabs.closeTab(tab.id)" />
</template>

<script setup>
import { computed } from "vue"

import GemPage from "@/features/gems/page/GemPage.vue"
import GemSetup from "@/features/gems/setup/GemSetup.vue"
import { useGemsStore } from "@/features/gems/store/gems"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import "@/platform/i18n/gemsTexts"

/** The tab of a Gem; without one, its setup. */
const props = defineProps({ tab: { type: Object, required: true } })

const id = computed(() => (props.tab.id.startsWith("gem:") ? props.tab.id.slice("gem:".length) : ""))
const tabs = useTabsStore()
const gems = useGemsStore()

function made(gem, wantsChat) {
  gems.put(gem)
  gems.beginChat = wantsChat ? gem.id : ""
  tabs.openTab({ kind: "gem", id: `gem:${gem.id}`, name: gem.name })
  tabs.closeTab(props.tab.id)
}
</script>
