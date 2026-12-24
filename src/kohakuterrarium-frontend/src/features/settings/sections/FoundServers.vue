<template>
  <section v-if="ready.length" class="kt-v2-card overflow-hidden" data-test="found-servers">
    <header class="flex flex-wrap items-center gap-2 px-4 py-3">
      <div class="flex-1 min-w-0 tight:basis-full">
        <h3 class="kt-text-body font-medium text-warm-700 dark:text-warm-200">{{ t("foundServers.title", { n: ready.length }) }}</h3>
        <p class="kt-text-caption mt-0.5 text-warm-500">{{ t("foundServers.hint") }}</p>
      </div>
      <KButton v-if="ready.length > 1" size="sm" variant="primary" :disabled="busy" data-test="found-all" @click="take(ready)">{{ t("foundServers.takeAll") }}</KButton>
    </header>
    <div v-for="place in places" :key="place.folder" class="kt-v2-edge border-t px-4 py-3" :data-folder="place.folder">
      <p class="kt-text-caption text-warm-500 min-w-0">
        <PathText v-if="place.folder" :path="place.folder" />
        <span v-else>{{ t("foundServers.everyProject") }}</span>
      </p>
      <ul class="flex flex-col divide-y divide-[var(--v2-line)]">
        <li v-for="one in place.servers" :key="one.id" class="flex tight:flex-wrap items-start gap-3 py-2" :data-server="one.name">
          <div class="flex-1 min-w-0 tight:basis-full">
            <p class="kt-text-body text-warm-700 dark:text-warm-200 [overflow-wrap:anywhere]">
              {{ one.name }}<span class="ml-2 kt-text-caption text-warm-500">{{ fileName(one.file) }}</span>
            </p>
            <p class="kt-text-caption mt-0.5 font-mono text-warm-500 [overflow-wrap:anywhere]">{{ one.target }}</p>
            <p v-for="note in notes(one)" :key="note" class="kt-text-caption mt-0.5 text-amber-shadow dark:text-amber-light [overflow-wrap:anywhere]">{{ note }}</p>
          </div>
          <KButton v-if="!one.why_not" class="shrink-0" size="sm" :disabled="busy" data-test="found-take" @click="take([one])">{{ t("foundServers.take") }}</KButton>
        </li>
      </ul>
      <p v-if="place.others" class="kt-text-caption mt-1 text-warm-500 [overflow-wrap:anywhere]" data-test="found-others">{{ othersText(place.others) }}</p>
    </div>
    <footer v-if="others.length" class="kt-v2-edge border-t px-4 py-2.5">
      <button type="button" class="kt-text-body text-iolite dark:text-iolite-light hover:underline text-left" @click="openExternal(guideUrl(GUIDE, locale))">{{ t("foundServers.guide") }}</button>
    </footer>
  </section>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import PathText from "@/design/PathText.vue"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { guideUrl } from "@/platform/links/guide"
import { openExternal } from "@/platform/links/openLinks"

const GUIDE = "coming-from-claude-code-or-codex"

/** The MCP servers Claude Code or Codex have in the user's projects, to take over with a press; gone when none is left that KT could start. */
const props = defineProps({ servers: { type: Array, default: () => [] } })
const emit = defineEmits(["taken"])

const { t, locale } = useI18n()
const servers = ref([])
const others = ref([])
const busy = ref(false)

const ready = computed(() => servers.value.filter((one) => !one.why_not && !one.off))
const places = computed(() => {
  const folders = [...new Set([...servers.value, ...others.value].map((one) => one.folder))]
  return folders.map((folder) => ({
    folder,
    servers: servers.value.filter((one) => one.folder === folder),
    others: others.value.find((one) => one.folder === folder),
  }))
})

const fileName = (path) => path.split(/[\\/]/).pop()

function notes(one) {
  return [one.why_not && t("foundServers.cannot", { why: one.why_not }), one.off && t("foundServers.off"), one.missing.length && t("foundServers.missing", { names: one.missing.join(", ") }), one.left_out.length && t("foundServers.leftOut", { names: one.left_out.join(", ") })].filter(Boolean)
}

function othersText({ agents, hooks, rules }) {
  const parts = [agents.length && t("foundServers.agents", { names: agents.join(", ") }), hooks && t("foundServers.hooks", { n: hooks }), rules && t("foundServers.rules", { n: rules })]
  return t("foundServers.others", { what: parts.filter(Boolean).join(" · ") })
}

async function look() {
  try {
    const found = await settingsAPI.foundMCP()
    servers.value = found.servers
    others.value = found.others
  } catch (err) {
    // An offer beside the list: without the right to take over there is none.
    console.debug("No found MCP servers", err)
  }
}

async function take(chosen) {
  busy.value = true
  try {
    const { names } = await settingsAPI.takeFoundMCP(chosen.map((one) => one.id))
    ElMessage.success(t("foundServers.taken", { names: names.join(", ") }))
    emit("taken")
  } catch (err) {
    ElMessage.error(apiErrorDetail(err) || t("settings.mcp.addFailed"))
  } finally {
    busy.value = false
  }
}

watch(() => props.servers, look, { immediate: true })
</script>
