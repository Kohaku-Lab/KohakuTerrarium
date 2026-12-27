<template>
  <ModalShell class="kt-v2" :title="t('settings.mcp.ofProject', { name: project.name })" data-test="project-servers" @close="$emit('close')">
    <p class="m-0 mb-4 kt-text-caption text-warm-500 leading-relaxed">{{ t("settings.mcp.ofProjectHint") }}</p>
    <LoadingLine v-if="!servers && !error" />
    <p v-else-if="servers && !servers.length" class="m-0 mb-4 kt-text-body text-warm-500">{{ t("settings.mcp.ofProjectNone") }}</p>
    <div v-else-if="servers" class="kt-v2-card mb-4 divide-y divide-[var(--v2-line)] overflow-hidden">
      <div v-for="server in servers" :key="server.name" class="flex items-start gap-3 px-4 py-3" data-test="project-server" :data-server="server.name">
        <div class="flex-1 min-w-0">
          <div class="kt-text-body font-mono text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]">{{ server.name }}</div>
          <div class="kt-text-caption font-mono text-warm-500 [overflow-wrap:anywhere]">{{ server.url || `${server.command} ${argsText(server.args)}` }}</div>
        </div>
        <KButton size="sm" variant="ghost" icon="i-carbon-trash-can" :disabled="busy" data-test="project-server-remove" @click="remove(server.name)">{{ t("common.remove") }}</KButton>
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
import { argsText } from "@/features/settings/modules/commandArgs"
import { projectsAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** The MCP servers that every session of a project has: which they are, adding and removing one. */
const props = defineProps({ project: { type: Object, required: true } })
/** `changed`: the project has other servers than before. */
const emit = defineEmits(["close", "changed"])

const { t } = useI18n()
const servers = ref(null)
const error = ref("")
const adding = ref(false)
const busy = ref(false)
const names = computed(() => (servers.value || []).map((one) => one.name))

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

async function remove(name) {
  busy.value = true
  try {
    await projectsAPI.removeServer(props.project.id, name)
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
