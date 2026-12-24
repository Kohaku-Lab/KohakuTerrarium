import { expect, it } from "vitest"

import { shiftInto } from "./useTyping"

const ROOM = [100, 500]

it.each([
  ["what lies in the room stays", [200, 400], [350, 380], 0],
  ["what hangs over the end comes in", [400, 700], [650, 680], -200],
  ["what hangs over the start comes in", [40, 340], [300, 330], 60],
  ["what is too long shows its end, where one writes", [300, 900], [850, 880], -400],
  ["a field at the start of what is too long stays in sight", [300, 900], [320, 350], -220],
])("%s", (_, around, field, by) => expect(shiftInto(around, field, ROOM)).toBe(by))
