<template>
  <ModalShell class="kt-v2" :title="t('settings.mcp.ofProject', { name: project.name })" data-test="project-servers" @close="$emit('close')">
    <p class="m-0 mb-4 kt-text-caption text-warm-500 leading-relaxed">{{ t("settings.mcp.ofProjectHint") }}</p>
    <LoadingLine v-if="!servers && !error" />
    <p v-else-if="servers && !servers.length" class="m-0 mb-4 kt-text-body text-warm-500">{{ t("settings.mcp.ofProjectNone") }}</p>
    <div v-else-if="servers" class="kt-v2-card mb-4 divide-y divide-[var(--v2-line)] overflow-hidden">
      <div v-for="server in servers" :key="server.name" class="flex items-start gap-3 px-4 py-3" data-test="project-server" :data-server="server.name">
        <div class="flex-1 min-w-0">
          <div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
            <span class="kt-text-body font-mono [overflow-wrap:anywhere]" :class="server.enabled ? 'text-warm-800 dark:text-warm-100' : 'text-warm-500'">{{ server.name }}</span>
            <span v-if="server.source !== 'project'" class="kt-text-caption text-warm-500">{{ t(`settings.mcp.whose.${server.source}`) }}</span>
          </div>
          <div class="kt-text-caption font-mono text-warm-500 [overflow-wrap:anywhere]">{{ server.about }}</div>
          <KButton v-if="server.source === 'project'" size="sm" variant="ghost" icon="i-carbon-trash-can" class="mt-1.5" :disabled="busy" data-test="project-server-remove" @click="change(() => projectsAPI.removeServer(project.id, server.name))">{{ t("common.remove") }}</KButton>
        </div>
        <el-switch class="shrink-0" :model-value="server.enabled" :disabled="busy" :aria-label="server.name" @change="(on) => change(() => projectsAPI.switchServer(project.id, server.name, on))" />
      </div>
    </div>
    <p v-if="error" class="m-0 mb-4 kt-text-caption text-coral" role="alert">{{ error }}</p>
    <KButton v-if="!adding" size="sm" variant="secondary" icon="i-carbon-add" data-test="project-server-add" @click="adding = true">{{ t("settings.mcp.addOne") }}</KButton>
    <McpPaste v-else :names="names" :read="(text) => projectsAPI.readServers(project.id, text)" :save="add" />
  </ModalShell>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import McpPaste from "./McpPaste.vue"

import KButton from "@/design/ActionButton.vue"
import LoadingLine from "@/design/LoadingLine.vue"
import ModalShell from "@/design/ModalShell.vue"
import { projectsAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** The MCP servers that every session of a project has: which they are, a switch for each and for those of every creature, adding and removing one. */
const props = defineProps({ project: { type: Object, required: true } })
/** `changed`: the project has other servers than before. */
const emit = defineEmits(["close", "changed"])

const { t } = useI18n()
const servers = ref(null)
const error = ref("")
const adding = ref(false)
const busy = ref(false)
const names = computed(() => (servers.value || []).filter((one) => one.source === "project").map((one) => one.name))

async function load() {
  error.value = ""
  try {
    servers.value = await projectsAPI.servers(props.project.id)
  } catch (err) {
    error.value = apiErrorDetail(err)
  }
}

async function add(added) {
  await projectsAPI.addServers(props.project.id, added)
  adding.value = false
  emit("changed")
  await load()
}

async function change(ask) {
  busy.value = true
  try {
    await ask()
    emit("changed")
    await load()
  } catch (err) {
    error.value = apiErrorDetail(err)
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>
