/**
 * What the page of a creature does with its files and its two conversations: what is
 * saved here, or written into the files by anybody, acts in the trial.
 */

import { computed, onMounted, reactive, ref } from "vue"

import { raiseAPI } from "@/features/studio/store/api"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

import { takeForKeeper } from "./begun"
import { useRaising } from "./useRaising"

const KEPT = "kt.studio.sides"
const sides = new Map(Object.entries(readLocalJsonPref(KEPT, null) || {}))

function keepSide(name, side) {
  sides.set(name, side)
  writeLocalJsonPref(KEPT, Object.fromEntries(sides))
}

/**
 * `name()` is the folder of the creature. `moved(name)` runs when it got another name;
 * the page goes there. `side` ("build" or "try") is where something waits for the user or
 * runs when the page opens, else where they were last.
 */
export function useRaised(name, { moved }) {
  const ws = useStudioWorkspaceStore()
  const creature = useStudioCreatureStore()
  const catalog = useStudioCatalogStore()

  const side = ref(sides.get(name()) || "try")
  const differs = ref(false)
  const saves = ref(0)
  const busy = ref(false)
  const errors = reactive({ trial: "", keeper: "" })
  let chosen = false
  const raising = useRaising(name, { onMoved, onFiles, onFirst })

  function show(which) {
    chosen = true
    side.value = which
    keepSide(name(), which)
  }

  function onFirst({ trial, keeper }) {
    if (chosen) return
    const at =
      (keeper.asks && "build") ||
      (trial.asks && "try") ||
      (keeper.busy && "build") ||
      (trial.busy && "try") ||
      sides.get(name()) ||
      (keeper.exists && "build")
    if (at) side.value = at
  }

  async function onFiles() {
    try {
      differs.value = (await creature.refresh()) === "differs"
    } catch {
      return
    }
    void ws.refresh().catch(() => {})
    void catalog.fetchAll()
  }

  /** The changes that are not saved go along to the new name. */
  function onMoved(to) {
    const { dirty, draft, saved } = creature
    if (dirty) creature.leaveDraft(saved.path.replace(/[^\\/]+$/, to), draft)
    sides.delete(name())
    keepSide(to, side.value)
    void ws.refresh().catch(() => {})
    moved(to)
  }

  async function reload() {
    saves.value = 0
    differs.value = false
    await creature.load(name())
  }

  /** Take the files as they are and leave what was changed here. */
  async function takeFiles() {
    creature.discard()
    await reload()
  }

  function discard() {
    if (differs.value) void takeFiles()
    else creature.discard()
  }

  /** Write the creature; whether that worked. */
  async function save() {
    if (!creature.dirty) return true
    if (creature.saving) return false
    const res = await creature.save()
    if (!res?.ok) return false
    saves.value += 1
    differs.value = false
    void raising.look()
    void ws.refresh().catch(() => {})
    return true
  }

  /** The trial answers with what the page shows, so changes are written before it is spoken to. */
  function beforeTrying() {
    if (creature.dirty && !differs.value) void save()
  }

  async function during(kind, work) {
    busy.value = true
    errors[kind] = ""
    try {
      await work()
    } catch (err) {
      errors[kind] = err?.message || String(err)
    } finally {
      busy.value = false
    }
  }

  const open = (kind, text = "") => during(kind, () => raising.open(kind, text))
  const startOver = (kind) => during(kind, () => raising.startOver(kind))
  const workIn = (folder) => during("trial", () => raising.workIn(folder))
  /** Wake the creature as its clock would, in front of the user. */
  const wake = (trigger) => {
    show("try")
    return during("trial", async () => {
      if (await save()) await raising.wake(trigger)
    })
  }

  /** Load two generations beside each other: the present one, and the one before unless `left` and `right` say others. */
  const compare = (left = "", right = "") =>
    during("trial", async () => {
      if (!(await save())) return
      const before = async () =>
        (await raiseAPI.generations(name())).generations.find((one) => !one.now)?.id || ""
      const first = left || (await before())
      try {
        await raising.change((asked) => raiseAPI.compare(asked, first, right))
      } catch (err) {
        await raising.look()
        throw err
      }
    })
  const sayToBoth = (messages) =>
    during("trial", () => raising.change((asked) => raiseAPI.sayToBoth(asked, messages)))
  const endComparison = () => during("trial", () => raising.change(raiseAPI.endComparison))
  const goBack = (generation) =>
    during("trial", () => raising.change((asked) => raiseAPI.goBack(asked, generation)))

  /** Say `text` to the keeper, in front of the user. */
  function askKeeper(text) {
    show("build")
    return open("keeper", text)
  }

  onMounted(() => {
    const begun = takeForKeeper(name())
    if (begun) void askKeeper(begun)
  })

  return {
    /** What it is called, also while its config cannot be read. */
    title: computed(() => creature.config.name || name()),
    state: raising.state,
    look: raising.look,
    side,
    show,
    /** The files were changed elsewhere while there are changes here. */
    differs,
    /** How often it was saved here. */
    saves,
    busy,
    /** Why a conversation could not be opened or changed, by its kind. */
    errors,
    reload,
    takeFiles,
    discard,
    save,
    beforeTrying,
    open,
    startOver,
    workIn,
    wake,
    /** Keep what the creature needs from the user: `{[variable]: value}`. */
    give: raising.give,
    compare,
    sayToBoth,
    endComparison,
    goBack,
    askKeeper,
  }
}
