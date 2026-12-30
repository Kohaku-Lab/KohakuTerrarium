/**
 * What the page of a creature does with its files and its two conversations: what is
 * saved here, or written into the files by anybody, acts in the trial.
 */

import { computed, onMounted, onUnmounted, reactive, ref, shallowRef, watch } from "vue"
import { ElMessage } from "element-plus"

import { creatureAPI, raiseAPI } from "@/features/studio/store/api"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

import { isTeam, keyOf, wholeOf } from "./address"
import { takeForKeeper } from "./begun"
import { useRaising } from "./useRaising"

const KEPT = "kt.studio.sides"
// So often a save begins anew at once when somebody else has just written.
const SAVES_AGAIN = 3
const sides = new Map(Object.entries(readLocalJsonPref(KEPT, null) || {}))

function keepSide(name, side) {
  sides.set(name, side)
  writeLocalJsonPref(KEPT, Object.fromEntries(sides))
}

/**
 * `name()` is what `raiseAPI` calls it, and `folder()` the folder of the creature that is open:
 * of a team the member's, "" for none. `moved(name)` runs when it got another name, under which the
 * page goes on, and `became(address, first)` as `onBecame` of `useRaising`; the page goes there.
 * `side` ("build" or "try") is where something waits for the user or runs when the page opens, else
 * where they were last.
 */
export function useRaised(name, { folder = name, moved, became }) {
  const ws = useStudioWorkspaceStore()
  const creature = useStudioCreatureStore()
  const catalog = useStudioCatalogStore()

  const side = ref(sides.get(keyOf(name())) || "build")
  const forward = ref(0)
  const words = shallowRef(null)
  const woken = ref(false)
  const differs = ref(false)
  const saves = ref(0)
  const busy = ref(false)
  const errors = reactive({ trial: "", keeper: "" })
  let chosen = false
  const raising = useRaising(name, { onMoved, onFiles, onFirst, onBecame })

  watch(
    () => raising.state.value?.trial?.busy,
    (_, before) => before && (woken.value = false),
  )

  // Why a conversation could not be opened is over once it is there, also when it came by itself.
  for (const kind of ["trial", "keeper"])
    watch(
      () => raising.state.value?.[kind]?.session_id,
      (id) => id && (errors[kind] = ""),
    )

  function show(which) {
    chosen = true
    side.value = which
    forward.value += 1
    keepSide(keyOf(name()), which)
  }

  /** Put `text` into the box of the keeper, in front of the user, who goes on writing. */
  function tellKeeper(text) {
    show("build")
    words.value = { text }
  }

  function onFirst({ trial, keeper }) {
    if (chosen) return
    const at =
      (keeper.asks && "build") ||
      (trial.asks && "try") ||
      (keeper.busy && "build") ||
      (trial.busy && "try") ||
      sides.get(keyOf(name())) ||
      (keeper.exists && "build")
    if (at) side.value = at
    if (keeper.asks || trial.asks || keeper.busy || trial.busy) forward.value += 1
  }

  /** Read the files again; whether that is done. The `first` time the page has just read the rest. */
  async function onFiles(first) {
    try {
      if (creature.name) differs.value = (await creature.refresh()) === "differs"
    } catch (err) {
      return !!err?.status
    }
    if (creature.loading || creature.saving) return false
    if (first) return true
    void ws.refresh().catch(() => {})
    void catalog.fetchAll()
    return true
  }

  let left = false
  onUnmounted(() => (left = true))
  let moving = false
  /** What is open goes on under the new name, with the changes that are not saved. */
  async function onMoved(to) {
    if (moving) return
    moving = true
    const from = name()
    try {
      await inTurn(async () => {
        const alone = !isTeam(from) && creature.saved
        const made = alone && (await creatureAPI.load(to).catch(() => null))
        if (left || keyOf(name()) !== keyOf(from)) return
        if (made) goOnAs(made)
        else if (alone && creature.dirty) {
          creature.leaveDraft(creature.saved.path.replace(/[^\\/]+$/, to), creature.draft)
          creature.discard()
        }
        sides.delete(keyOf(from))
        keepSide(isTeam(from) ? keyOf({ of: "teams", name: to }) : to, side.value)
        void ws.refresh().catch(() => {})
        moved(to)
      })
    } finally {
      moving = false
    }
  }

  /** Both conversations go on where it is raised now. */
  function onBecame(at, first) {
    keepSide(keyOf(at), side.value)
    void ws.refresh().catch(() => {})
    became?.(at, first)
  }

  async function reload() {
    saves.value = 0
    differs.value = false
    if (folder()) await creature.load(folder())
    else creature.close()
  }

  /** Take the files as they are and leave what was changed here. */
  async function takeFiles() {
    creature.discard()
    await reload()
  }

  /** Where both changed the same thing, what is here counts. */
  async function keepMine() {
    await creature.refresh({ mine: true })
    differs.value = false
    await save()
  }

  /** What was saved last, without the picture, which every session wears at once. */
  const withoutLook = () =>
    JSON.stringify({
      ...creature.saved,
      config: { ...creature.saved?.config, look: "" },
      effective: null,
    })

  // Saves and a change to another folder run one after the other.
  let last = Promise.resolve()
  function inTurn(work) {
    const done = last.then(work)
    last = done.catch(() => {})
    return done
  }

  /** Write the creature with what others wrote meanwhile; whether that worked. */
  const save = () => inTurn(() => write())

  function goOnAs(made) {
    saves.value = 0
    differs.value = false
    creature.goOnAs(made)
  }

  /** Go on with the copy of the creature that `make()` answers with, once its folder is open. */
  const goOnAsCopy = (make) =>
    inTurn(async () => {
      const made = await make()
      goOnAs(made)
      return made
    })

  /** Whether it has another name by now; the page goes on there, and saves. */
  async function gotName() {
    const found = await raiseAPI.look(name()).catch(() => null)
    if (found?.moved_to) void raising.look()
    return !!found?.moved_to
  }

  async function write(again = SAVES_AGAIN) {
    if (!creature.dirty) return true
    if (creature.saving || differs.value) return false
    try {
      differs.value = (await creature.refresh()) === "differs"
    } catch (err) {
      // Written under the old name it would be a second creature. Else the save itself tells why.
      if (err?.status === 404 && (await gotName())) return false
    }
    if (differs.value) return false
    if (!creature.dirty) return true
    const before = withoutLook()
    const res = await creature.save()
    if (res?.changed && again) return write(again - 1)
    if (!res?.ok) return false
    if (withoutLook() !== before) saves.value += 1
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
  const wake = (trigger, whose = "") => {
    show("try")
    return during("trial", async () => {
      if (!(await save())) return
      woken.value = true
      await raising.wake(trigger, whose)
    })
  }

  /** Load two generations beside each other: the present one, and the one before unless `left` and
   *  `right` say others; or the present one with and `without` a plugin. */
  const compare = (left = "", right = "", without = "") =>
    during("trial", async () => {
      if (!(await save())) return
      const before = async () =>
        (await raiseAPI.generations(name())).generations.find((one) => !one.now)?.id || ""
      const first = left || without ? left : await before()
      try {
        await raising.change((asked) => raiseAPI.compare(asked, first, right, without))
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

  /** Change who is in the team by `work(address)`, one of `raiseAPI`; the page goes where it leads. */
  async function regroup(work) {
    if (busy.value || !(await save())) return
    const asked = name()
    busy.value = true
    try {
      const { of, name: now } = await work(wholeOf(asked))
      if (keyOf(asked) !== keyOf(name())) return
      if (of === "creatures") onBecame(now, false)
      else await raising.look()
    } catch (err) {
      ElMessage.error(err?.message || String(err))
    } finally {
      busy.value = false
    }
  }

  /** Say `text` to the keeper, in front of the user. */
  function askKeeper(text) {
    show("build")
    return open("keeper", text)
  }

  onMounted(() => {
    const begun = isTeam(name()) ? "" : takeForKeeper(name())
    if (begun) void askKeeper(begun)
  })

  return {
    /** What it is called, also while its config cannot be read. */
    title: computed(() => name().member || creature.config.name || name().name || name()),
    state: raising.state,
    look: raising.look,
    side,
    show,
    /** Counts how often a conversation came to the front by itself or by a button of the page. */
    forward,
    /** `{text}` for the box of the keeper, null once it is there. */
    words,
    /** The box has taken them. */
    wordsTold: () => (words.value = null),
    tellKeeper,
    /** The files were changed elsewhere while there are changes here. */
    differs,
    /** How often it was saved here. */
    saves,
    busy,
    /** Why a conversation could not be opened or changed, by its kind. */
    errors,
    reload,
    takeFiles,
    keepMine,
    save,
    goOnAsCopy,
    beforeTrying,
    open,
    startOver,
    workIn,
    wake,
    /** Whether what the trial does now began with that. */
    woken,
    /** Keep what the creature needs from the user: `{[variable]: value}`. */
    give: raising.give,
    compare,
    sayToBoth,
    endComparison,
    goBack,
    regroup,
    askKeeper,
  }
}
