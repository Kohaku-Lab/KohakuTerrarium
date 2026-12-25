import { expect, it } from "vitest"

import { statusHint, statusText } from "@/features/history/list/statusText"
import { historyRow } from "@/state/sessions/saved/historyRows"

const t = (key, given = {}) => [key, ...Object.values(given)].join(" ")

it("names the port of the KT that alone brings a session back", () => {
  for (const stop_reason of ["crash", "shutdown"]) {
    const [there, here] = [8001, undefined].map((of_port) =>
      historyRow({ name: "tides", stop_reason, of_port }),
    )
    for (const say of [statusText, statusHint]) {
      expect(say(there, t)).toMatch(/ 8001$/)
      expect(say(here, t)).not.toMatch(/ofPort|8001/)
    }
  }
})
