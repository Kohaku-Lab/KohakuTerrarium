// @vitest-environment node
import { expect, it } from "vitest"

import { readableNote } from "./senderNote"

const t = (key, { why }) => `<${key.split(".").pop()} ${why}>`

it.each([
  ["All done.", "All done."],
  ["[Note: buy milk]", "[Note: buy milk]"],
  ["[Note: the sender finished this turn without a written answer.]", "<nothing >"],
  [
    "half\n[Note: the sender did not finish this turn. It failed: no key.]",
    "half\n<failed no key>",
  ],
  ["[Note: the sender did not finish this turn. It was stopped: budget.]", "<stopped budget>"],
  ["[Note: the sender did not finish this turn. It was interrupted.]", "<interrupted >"],
])("shows %j as %j", (text, shown) => expect(readableNote(text, t)).toBe(shown))
