import { awayText, isOpenQuestion } from "@/features/chat/message/refused/fileNote.js"
import { keyName, untilText } from "@/features/models/keys/keyState.js"
import { sentences } from "@/platform/i18n/sentences.js"
import { inPageLanguage } from "@/platform/api/said.js"
import { refusalReason } from "./refusal.js"
import { saidOfService } from "./refusedTool.js"

/** The part or plugin a note is about, with its hook and its package. */
function partNamed(note) {
  const name = [note.part, note.hook].filter(Boolean).join(" · ") || note.plugin
  return note.package ? `${name} (${note.package})` : name
}

/**
 * The line of a note about the session: what its file lacks, or what happened elsewhere.
 * `machine` is the other machine that keeps the file, "" for this server.
 */
export function fileNoteText(t, note, machine = "") {
  if (note.kind === "away") return awayText(t, note)
  if (isOpenQuestion(note)) {
    const cut = t("chat.fileNote.answering", { machine: note.machine })
    return note.waits ? `${cut} ${t("chat.fileNote.answerWaits")}` : cut
  }
  if (note.kind === "goes_on_here") return t("chat.fileNote.goesOnHere", { machine: note.machine })
  if (note.kind === "went_on") return t("chat.fileNote.wentOn", { session: note.session || "" })
  if (note.kind === "damaged") {
    return t(note.from_old ? "chat.fileNote.damagedWithOld" : "chat.fileNote.damaged")
  }
  if (note.kind === "began_as_bud") {
    const began = t("chat.fileNote.beganAsBud", { of: note.of })
    return note.folder ? `${began}\n${t("chat.fileNote.budWorksIn", note)}` : began
  }
  if (note.kind === "cut_off") return t("node.turnCutOff")
  if (note.kind === "new_conversation" && note.told) {
    return t(note.cut ? "chat.fileNote.newWithTextCut" : "chat.fileNote.newWithText")
  }
  if (note.kind === "new_conversation") {
    return t(note.elsewhere ? "chat.fileNote.newElsewhere" : "chat.fileNote.newConversation")
  }
  if (note.kind === "picture_left_out") {
    const named = { service: note.service, count: note.count, agent: note.subagent }
    const by = note.side ? "Side" : note.subagent ? "By" : ""
    const what = note.recording ? "recording" : "picture"
    const left = t(`chat.fileNote.${what}LeftOut${by}`, named)
    return [left, refusalReason(t, note)].filter(Boolean).join(" ")
  }
  if (note.kind === "key_changed") {
    const named = (name) => keyName(name, t)
    const left = note.passed.map(({ name, why, until }) =>
      t(`chat.fileNote.key.${why}${until ? "Until" : ""}`, {
        key: named(name),
        service: note.service,
        time: until ? untilText(until) : "",
      }),
    )
    const now = `chat.fileNote.key.now${note.subagent ? "By" : ""}`
    return sentences(...left, t(now, { key: named(note.key), agent: note.subagent }))
  }
  if (note.kind === "needs_converter") {
    const names = note.names.join(", ")
    const key = note.subagent ? "chat.fileNote.needsConverterBy" : "chat.fileNote.needsConverter"
    return t(key, { names, agent: note.subagent })
  }
  if (note.kind === "mcp_missing") {
    const missing = t("chat.fileNote.mcpMissing", { server: note.server })
    return [missing, saidOfService(t, note.error) || note.error].join("\n")
  }
  if (note.kind === "key_missing") {
    const where = note.options ? "Options" : note.file ? "File" : "Command"
    return t(`chat.fileNote.keyMissing${where}`, note)
  }
  if (note.kind === "plugin_failed") {
    const failed = t("chat.fileNote.pluginFailed", {
      plugin: partNamed({ plugin: note.plugin, package: note.package }),
      hook: note.hook,
    })
    return [failed, inPageLanguage(note, "error")].join("\n")
  }
  if (note.kind === "call_unchecked") {
    const plugin = partNamed({ plugin: note.plugin, package: note.package })
    const went = t("chat.fileNote.callUnchecked", { plugin, tool: note.tool })
    return [went, inPageLanguage(note, "error")].join("\n")
  }
  if (note.kind === "guard_failed") {
    const plugin = partNamed({ plugin: note.plugin, package: note.package })
    return [t("chat.fileNote.guardFailed", { plugin }), inPageLanguage(note, "error")].join("\n")
  }
  if (note.kind === "held_up") {
    return t("chat.fileNote.heldUp", { part: partNamed(note), seconds: note.seconds })
  }
  if (note.kind === "output_failed") {
    return [
      t("chat.fileNote.outputFailed", { part: partNamed(note) }),
      inPageLanguage(note, "error"),
    ].join("\n")
  }
  if (note.kind === "limit_above") return t("chat.fileNote.limitAbove", note)
  if (note.kind === "money_not_counted") {
    const why = note.why === "subscription" ? "Subscription" : "Price"
    const key = `chat.fileNote.notCounted${why}${note.model ? "" : "By"}`
    const said = t(key, { model: note.model })
    return why === "Price" ? `${said} ${t("chat.fileNote.givePrice")}` : said
  }
  if (note.kind === "facts_missing") {
    const missing = note.missing.map((one) => t(`chat.fileNote.fact.${one}`)).join("; ")
    return [t("chat.fileNote.factsMissing", { missing }), inPageLanguage(note, "error")].join("\n")
  }
  if (note.kind === "text_repeated") {
    return t("chat.fileNote.textRepeated", { part: partNamed(note) })
  }
  if (note.kind === "little_room") {
    const sizes = { room: note.room.toLocaleString(), most: note.most.toLocaleString() }
    return t(note.most ? "chat.fileNote.lessRoom" : "chat.fileNote.littleRoom", {
      ...note,
      ...sizes,
    })
  }
  if (note.kind === "request_cut" || note.kind === "long_message") {
    const sizes = { size: note.size.toLocaleString(), room: note.room.toLocaleString() }
    const key = note.kind === "long_message" ? "longMessage" : "requestCut"
    return t(`chat.fileNote.${key}`, { ...note, ...sizes })
  }
  if (note.kind === "calls_as_text") return t("chat.fileNote.callsAsText", { model: note.model })
  if (note.kind === "not_in_branch") {
    const said = []
    if (note.were?.length)
      said.push(t("chat.fileNote.notInBranchWere", { names: note.were.join(", ") }))
    if (note.maybe?.length)
      said.push(t("chat.fileNote.notInBranchMaybe", { names: note.maybe.join(", ") }))
    if (note.machines?.length)
      said.push(t("chat.fileNote.notInBranchMachines", { machines: note.machines.join(", ") }))
    return said.join("\n")
  }
  if (note.kind === "folder_gone") return t("chat.fileNote.folderGone", { folder: note.folder })
  if (note.kind === "model_gone") {
    const error = inPageLanguage(note, "error").split("\n")[0]
    return t(note.now ? "chat.fileNote.modelGone" : "chat.fileNote.noModelLeft", {
      model: note.model,
      now: note.now,
      error,
    })
  }
  if (note.kind === "not_saved") {
    const error = inPageLanguage(note, "error")
    return t(machine ? "chat.fileNote.notSavedOn" : "chat.fileNote.notSaved", { error, machine })
  }
  const parts = []
  if (note.entries) parts.push(t("chat.fileNote.entries", { count: note.entries }))
  if (note.others) parts.push(t("chat.fileNote.others", { count: note.others }))
  if (note.conversation) parts.push(t("chat.fileNote.conversation"))
  return [t("chat.fileNote.unreadable"), ...parts.map((part) => `· ${part}`)].join("\n")
}
