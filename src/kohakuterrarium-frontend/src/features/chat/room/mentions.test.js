import { expect, it } from "vitest"

import { mentionable } from "./mentions"
import { begunMention, withPicked } from "@/features/session/chat/mention/begunWord"

const begun = (text) => begunMention(text, text.length)

it("sees a name begun after an @ that starts a word", () => {
  expect(begun("hi @Pa")).toEqual({ start: 3, word: "pa" })
  expect(begun("(@")).toEqual({ start: 1, word: "" })
  expect(begun("me@home")).toBe(null)
  expect(begun("@pa inter")).toBe(null)
  expect(begunMention("@pa later", 2)).toEqual({ start: 0, word: "p" })
})

it("lists names that begin with the word first, then those that wrote last", () => {
  const members = ["ann", "tester", "writer", "architect"].map((name) => ({ name }))
  const rows = [
    { sender: "ann", senderId: "1" },
    { sender: "architect", senderId: "2" },
    { sender: "human" },
  ]
  const list = (word) => mentionable(members, rows, word).map((m) => m.name)
  expect(list("te")).toEqual(["tester", "architect", "writer"])
  expect(list("")).toEqual(["architect", "ann", "tester", "writer"])
  expect(list("zz")).toEqual([])
})

it("writes the name with one space after it and the caret behind", () => {
  expect(withPicked("hi @te there", 3, 6, "@tester")).toEqual({
    text: "hi @tester there",
    caret: 11,
  })
  expect(withPicked("hi", 2, 2, "@ann").text).toBe("hi @ann ")
})
