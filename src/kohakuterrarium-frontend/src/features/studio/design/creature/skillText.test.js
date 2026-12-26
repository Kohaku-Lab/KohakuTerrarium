// @vitest-environment node
import { expect, it } from "vitest"

import { readSkill, writeSkill } from "@/features/studio/design/creature/skillText"

const FILE =
  "---\nname: ferns\ndescription: >-\n  How to look\n  after ferns\nallowed-tools: [read]\n---\n\nMist them.\n"

it("reads a description over several lines and the text below", () => {
  expect(readSkill(FILE)).toEqual({ description: "How to look after ferns", body: "Mist them.\n" })
})

it("writes one of the two and leaves the rest of the file", () => {
  const next = writeSkill(FILE, { description: 'Ferns: "misting"' })
  expect(next).toBe(
    '---\nname: ferns\ndescription: "Ferns: \\"misting\\""\nallowed-tools: [read]\n---\n\nMist them.\n',
  )
  expect(readSkill(next).description).toBe('Ferns: "misting"')
  expect(readSkill(writeSkill(FILE, { body: "Water them." })).body).toBe("Water them.")
})

it("begins a file that is not there", () => {
  expect(
    readSkill(writeSkill("", { name: "moss", description: "Moss", body: "Rain water." })),
  ).toEqual({
    description: "Moss",
    body: "Rain water.",
  })
})
