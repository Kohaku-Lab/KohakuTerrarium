import { describe, expect, it } from "vitest"

import { patchQuestion, withQuestionsBeside } from "@/features/chat/store/questions"
import {
  allShown,
  answerIn,
  answeredByTyping,
  callsAfterYes,
  endOf,
  formerOf,
  versionsOf,
} from "@/features/questions/model"

const t = (key, values) => (values ? `${key}:${values.n}` : key)
const asked = (number, payload = {}, more = {}) => ({
  role: "ui_event",
  uiEventType: "ask_text",
  eventId: `q_1a2b3c-${number}`,
  interactive: true,
  payload: { question_id: "q_1a2b3c", number, wait: true, ...payload },
  ...more,
})

it("takes in what managers say to it beside the calls that were made", () => {
  const message = asked(1)
  patchQuestion(message, { state: { done: [0] } })
  patchQuestion(message, { state: { said: [{ by: "Ruby", text: "wait" }] } })
  expect(message.payload).toMatchObject({ done: [0], said: [{ by: "Ruby", text: "wait" }] })
})

it("folds the calls of tools that the sentence of the yes stands for, never a command", () => {
  const [command, press] = [{ tool: "bash", shown: "git merge x" }, { tool: "browser_act" }]
  const split = (spec) =>
    Object.values(callsAfterYes(spec)).map((calls) => calls.map((call) => call.at))
  expect(split({ yes: "I press it", then: [press, command] })).toEqual([[1], [0]])
  // Nothing else says what a yes does then.
  expect(split({ then: [press, command] })).toEqual([[0, 1], []])
  // Cards of an older KT do not name the tool.
  expect(split({ yes: "Merge it", then: [{ shown: "git merge x" }] })).toEqual([[0], []])
  expect(split({ yes: "Merge it" })).toEqual([[], []])
})

describe("words typed in the chat", () => {
  const other = asked(1, { question_id: "q_ffffff" }, { eventId: "q_ffffff-1" })
  it.each([
    ["the one a creature stands still for", [asked(1)], "q_1a2b3c-1"],
    ["none when it goes on", [asked(1, { wait: false })], undefined],
    ["none when it was answered", [asked(1, {}, { replied: true })], undefined],
    ["none when two stand still", [asked(1), other], undefined],
    ["the waiting one beside one that goes on", [asked(1, { wait: false }), other], "q_ffffff-1"],
  ])("answer %s", (_, messages, id) => {
    expect(answeredByTyping(messages)?.eventId).toBe(id)
  })
})

describe("the message that brings an answer", () => {
  it.each([
    ['[answer to q_1a2b3c "Merge?"] yes', "question.saidYes"],
    [
      '[answer to q_1a2b3c "Merge?"] yes. The calls you listed run without asking again.',
      "question.saidYes",
    ],
    [
      '[answer to q_1a2b3c "Merge?"] yes. Now run the commands you listed, just as they stand on the card.',
      "question.saidYes",
    ],
    [
      '[answer to q_1a2b3c "Merge?"] yes, with what is said below. Do that first; then run the commands you listed.\n- a.png: out\n- b.png: out',
      "question.saidYes\n- a.png: out\n- b.png: out",
    ],
    ['[answer to q_1a2b3c "Merge?"] - a.png: darker', "a.png: darker"],
    [
      '[answer to q_1a2b3c "Merge?"] - a.png: darker\n- b.png: out',
      "\n- a.png: darker\n- b.png: out",
    ],
    ['[answer to q_1a2b3c "Merge?"] no, or not now\nlater', "question.saidNo · later"],
    ['[answer to q_1a2b3c "Merge?"] picked "Serif, bold"\nsmall', "Serif, bold · small"],
    [
      '[answer to q_1a2b3c "Merge?"] yes. but leave out the second file',
      "yes. but leave out the second file",
    ],
    ['[answer to q_1a2b3c "Merge?"] yesterday was better', "yesterday was better"],
    ['[answer to q_1a2b3c "Merge?"] picked the wrong one', "picked the wrong one"],
  ])("%s", (text, said) => {
    expect(answerIn(text, t)).toMatchObject({ title: "Merge?", text: said })
  })

  it("names who answered, and leaves any other text alone", () => {
    expect(answerIn('[answer to q_1a2b3c "A "b"?" from Ann] fine', t)).toEqual({
      title: 'A "b"?',
      by: "Ann",
      text: "fine",
    })
    expect(answerIn("I saw [answer to q_1a2b3c]", t)).toBeNull()
    expect(answerIn([{ type: "text", text: "x" }], t)).toBeNull()
  })
})

it("says how a question ended", () => {
  const spec = { options: [{ id: "1", label: "Serif" }] }
  const replied = (repliedActionId, repliedValues) => ({ repliedActionId, repliedValues })
  expect(endOf(spec, replied("submit", { selected: "1", text: "but\nbold" }), t)).toBe(
    "Serif · but bold",
  )
  expect(endOf(spec, replied("submit", { remarks: [{}, {}] }), t)).toBe("question.remarks:2")
  expect(endOf(spec, { ended: "settled", repliedValues: { text: "OK" } }, t)).toBe("OK")
  expect(endOf(spec, {}, t)).toBe("")
})

it("knows the same file of the version before, and only when it changed", () => {
  const file = (sha256) => ({ kind: "file", name: "a.diff", url: `/${sha256}`, sha256 })
  const versions = [asked(2, { show: [file("two")] }), asked(1, { show: [file("one")] })]
  const now = versions[0]
  expect(versionsOf(versions, "q_1a2b3c").map((one) => one.payload.number)).toEqual([1, 2])
  expect(formerOf(allShown(now.payload)[0], now, versionsOf(versions, "q_1a2b3c")).url).toBe("/one")
  const same = [asked(1, { show: [file("two")] }), now]
  expect(formerOf(allShown(now.payload)[0], now, same)).toBeNull()
})

it("shows a question of a turn that is not loaded once, also after that turn came", () => {
  const chat = { messagesByTab: { a: [] }, questionsBesideByTab: { a: [asked(1)] } }
  expect(withQuestionsBeside(chat, "a")).toHaveLength(1)
  chat.messagesByTab.a = [asked(1)]
  expect(withQuestionsBeside(chat, "a")).toHaveLength(1)
})
