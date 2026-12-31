/** Keeping what a running session has become: its team as a terrarium, or one of its creatures in Studio. */

import { ElMessage, ElMessageBox } from "element-plus"

import { setAppMode } from "@/state/tabs/useAppMode"
import { raiseAPI } from "@/features/studio/store/api"
import { goStudio } from "@/state/tabs/useStudioRoute"
import { useStudioWorkspace } from "@/features/studio/app/useStudioWorkspace"
import { leaveForKeeper } from "@/features/studio/raise/begun"
import { useI18n } from "@/platform/i18n/i18n"
import { listText } from "@/platform/i18n/listText"

const TAKEN = 409
/** The kinds of what stays behind that are told in the same words. */
const SWITCHED_OFF = ["tool", "subagent", "plugin", "skill"]

/** The message about what stayed behind last. */
let told = null

export function useLeaving() {
  const { t } = useI18n()
  const { ws, openWorkspace } = useStudioWorkspace()
  // The words of the menu, without the dots that promise a question.
  const title = () => t("shell.leave.team").replace(/\s*(…|\.{3})$/, "")
  const say = (err) => void ElMessage.error(err?.message || String(err))

  /** Say what the files have no place for, until the user has read it. */
  function tellBehind(left) {
    told?.close()
    told = null
    if (!left?.length) return
    const named = ({ creature, kind, name }) => {
      const what = t(`shell.leave.behind.${SWITCHED_OFF.includes(kind) ? "off" : kind}`, { name })
      return creature ? t("shell.leave.behind.of", { creature, what }) : what
    }
    told = ElMessage({
      type: "warning",
      message: t("shell.leave.behind", { what: listText(left.map(named)) }),
      duration: 0,
      showClose: true,
    })
  }

  /** What the user answers to a question; null when they leave it. */
  const answerOf = (asked) => asked.then((answer) => answer).catch(() => null)

  /** Save it under `name`; whether that is done or the user left it. */
  async function save(session, name, replace = false) {
    try {
      const saved = await raiseAPI.saveTeam(session, name, replace)
      if (ws.root === saved.root) void ws.refresh().catch(() => {})
      ElMessage.success(t("shell.leave.saved", { name: saved.name }))
      tellBehind(saved.left)
      return true
    } catch (err) {
      if (err?.status !== TAKEN) throw err
    }
    const yes = await answerOf(
      ElMessageBox.confirm(t("shell.leave.taken", { name }), title(), {
        confirmButtonText: t("shell.leave.replace"),
        cancelButtonText: t("common.cancel"),
      }),
    )
    return yes ? save(session, name, true) : false
  }

  /** Ask for a name, with the one it was saved under or its own at hand, and save the team. */
  async function saveTeam(session) {
    try {
      const { name } = await raiseAPI.teamOf(session)
      const answer = await answerOf(
        ElMessageBox.prompt(t("shell.leave.teamHint"), title(), {
          inputValue: name,
          inputPattern: /\S/,
          inputErrorMessage: t("shell.leave.nameNeeded"),
          confirmButtonText: t("common.save"),
          cancelButtonText: t("common.cancel"),
        }),
      )
      if (answer) await save(session, answer.value.trim())
    } catch (err) {
      say(err)
    }
  }

  /** Make a creature of one in the session and open it, where the keeper reads what was said. */
  async function makeCreature(session, creature) {
    try {
      const made = await raiseAPI.creatureFrom(session, creature)
      if (made.conversation)
        leaveForKeeper(made.name, t("shell.leave.fromTalk", { file: made.conversation }))
      if (ws.root === made.root) await ws.refresh()
      else await openWorkspace(made.root)
      goStudio({ view: "creature", name: made.name })
      setAppMode("studio")
      tellBehind(made.left)
    } catch (err) {
      say(err)
    }
  }

  return { saveTeam, makeCreature }
}
