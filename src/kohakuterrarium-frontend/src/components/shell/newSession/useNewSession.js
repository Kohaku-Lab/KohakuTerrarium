/**
 * What a new session is made of and the start of it, for the dialog and the
 * phone's sheet: a creature or a recipe (`mode`, `configPath`), its name, the
 * machine and the working directory, which starts as the one last used on that
 * machine. `initial` may give `{ mode, config, pwd, name }`.
 */

import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { rememberConfig } from "@/components/shell/newSession/lastConfig"
import { lastWorkdir, rememberWorkdir } from "@/components/shell/newSession/lastWorkdir"
import { useClusterStore } from "@/stores/cluster"
import { useTabsStore } from "@/stores/tabs"
import { configAPI, projectsAPI } from "@/utils/api"
import { randomNameFor } from "@/utils/randomName"

const KINDS = ["creature", "terrarium"]

export function useNewSession(initial = {}) {
  const tabs = useTabsStore()
  const cluster = useClusterStore()

  const mode = ref(KINDS.includes(initial.mode) ? initial.mode : KINDS[0])
  const name = ref(initial.name || "")
  const namePlaceholder = ref(randomNameFor(mode.value))
  const onNode = ref(initialNode(mode.value))
  const pwd = ref(initial.pwd || "")
  const pwdTouched = ref(Boolean(initial.pwd))
  const projects = ref([])
  const nodeProjects = computed(() => {
    const node = onNode.value || (cluster.isCluster ? "" : "_host")
    if (!node) return []
    return projects.value.filter((p) => !p.hidden && (p.node || "_host") === node)
  })
  const configPath = ref(initial.config || "")
  const starting = ref(false)
  const error = ref("")
  let pwdRequest = 0

  function initialNode(kind) {
    // A cluster runs work on a worker: creatures pick one (SitePicker fills it), recipes wait for a choice.
    if (!cluster.isCluster) return "_host"
    return kind === "creature" ? "_host" : ""
  }

  const siteReady = computed(() => {
    if (!onNode.value) return false
    return !(cluster.isCluster && mode.value === "terrarium" && onNode.value === "_host")
  })
  const canSubmit = computed(
    () => !starting.value && siteReady.value && !!pwd.value.trim() && !!configPath.value.trim(),
  )

  function setMode(next) {
    if (next === mode.value) return
    mode.value = next
    configPath.value = ""
    error.value = ""
    if (!name.value.trim()) namePlaceholder.value = randomNameFor(next)
    onNode.value = initialNode(next)
  }

  function rerollName() {
    namePlaceholder.value = randomNameFor(mode.value)
    name.value = ""
  }

  /** Use this folder, also after the machine changes. */
  function setPwd(path) {
    pwd.value = path
    pwdTouched.value = true
  }

  async function refreshPwd() {
    const request = ++pwdRequest
    if (!pwdTouched.value) {
      pwd.value = lastWorkdir(onNode.value)
      if (pwd.value) return
    }
    if (!onNode.value) return
    try {
      const info = await configAPI.getServerInfo({ onNode: onNode.value })
      const folder = info?.workdir || info?.cwd
      if (request === pwdRequest && folder && !pwdTouched.value) pwd.value = folder
    } catch {
      /* the field stays editable */
    }
  }

  // Paths are machine-specific: a new machine clears the chosen config and re-reads its directory.
  watch(
    onNode,
    () => {
      configPath.value = ""
      error.value = ""
      refreshPwd()
    },
    { flush: "sync" },
  )

  /** Start this creature or recipe; another kind may need another machine. */
  function choose({ kind, configPath: path }) {
    setMode(kind)
    configPath.value = path
    error.value = ""
  }

  /** Start it and open `openMode`; its id, or null with `error` set. */
  async function start(openMode = "chat") {
    if (!canSubmit.value) return null
    starting.value = true
    error.value = ""
    try {
      const workdir = pwd.value.trim()
      const config = configPath.value.trim()
      const id = await tabs.createSession({
        kind: mode.value,
        configPath: config,
        pwd: workdir,
        name: name.value.trim() || namePlaceholder.value,
        attachMode: openMode,
        onNode: onNode.value,
      })
      rememberWorkdir(onNode.value, workdir)
      rememberConfig(onNode.value, { kind: mode.value, configPath: config })
      return id
    } catch (err) {
      error.value = err?.response?.data?.detail || err?.message || String(err)
      return null
    } finally {
      starting.value = false
    }
  }

  onMounted(() => {
    refreshPwd()
    projectsAPI
      .list()
      .then(({ projects: rows }) => {
        projects.value = rows ?? []
      })
      .catch(() => {})
  })
  onBeforeUnmount(() => {
    pwdRequest += 1
  })

  return {
    mode,
    name,
    namePlaceholder,
    onNode,
    pwd,
    nodeProjects,
    configPath,
    starting,
    error,
    canSubmit,
    setMode,
    choose,
    setPwd,
    rerollName,
    start,
  }
}
