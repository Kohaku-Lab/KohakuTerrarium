import { describe, expect, it } from "vitest"

import { _replayEvents } from "@/features/chat/store/chat"
import { goesOnKey } from "@/features/chat/store/inbound/inboundMessage"

describe("the note of a restart", () => {
  const text = "[The server restarted while you were in the middle of your last turn.]"
  const row = (type, event_id, turn_index, extra) => ({
    type,
    event_id,
    turn_index,
    branch_id: 1,
    ...extra,
  })

  it("is no message of the user, also in sessions that store it as one", () => {
    const input = { content: text, source: "resume" }
    const said = (content) => ({ content, source: "web" })
    const { messages } = _replayEvents(
      [],
      [
        row("user_input", 1, 1, said("first")),
        row("user_message", 2, 1, said("first")),
        row("user_input", 3, 2, input),
        row("user_message", 4, 2, input),
        row("user_input", 5, 3, said("second")),
        row("user_message", 6, 3, said("second")),
        row("user_input", 7, 3, { ...said("other"), branch_id: 2 }),
        row("user_message", 8, 3, { ...said("other"), branch_id: 2 }),
      ],
    )
    expect(messages.map((m) => m.role)).toEqual(["user", "trigger", "user"])
    expect(messages[1]).toMatchObject({ triggerName: "server_restart", triggerContent: text })
    // The versions of a turn after it stand at that turn's message.
    expect(messages[0].branches).toBeUndefined()
    expect(messages[2]).toMatchObject({ content: "other", userGroupCount: 2 })
  })

  it("is a notice when it is logged as one", () => {
    const notice = { activity: "trigger_fired", trigger_id: "server_restart", content: text }
    const event = row("inbound_message", 1, 1, { content: text, notice })
    expect(_replayEvents([], [event]).messages).toMatchObject([
      { role: "trigger", triggerName: "server_restart", triggerContent: text },
    ])
    expect(goesOnKey("server_restart")).toBe("chat.row.serverRestarted")
    expect(goesOnKey("creatures_crash")).toBe("chat.row.processEnded")
    expect(goesOnKey("call_cut")).toBe("chat.row.callCut")
    expect(goesOnKey("thought_cut")).toBe("chat.row.thoughtCut")
    expect(goesOnKey("call_lost")).toBe("chat.row.callLost")
  })
})

describe("trigger events keep the trigger's ui_name", () => {
  it.each([
    [
      {
        type: "activity",
        activity_type: "trigger_fired",
        trigger_id: "trigger_3f",
        ui_name: "qq_feed",
        content: "hi",
      },
    ],
    [{ type: "trigger_fired", trigger_id: "trigger_3f", ui_name: "qq_feed", content: "hi" }],
  ])("records triggerName and triggerUiName from %o", (event) => {
    const { messages } = _replayEvents([], [event])
    const trigger = messages.find((m) => m.role === "trigger")
    expect(trigger).toMatchObject({ triggerName: "trigger_3f", triggerUiName: "qq_feed" })
  })
})
