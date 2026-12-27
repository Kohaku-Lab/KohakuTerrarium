import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

import AddContainer from "./AddContainer.vue"
import PlaceCheck from "./PlaceCheck.vue"
import PlaceLine from "./PlaceLine.vue"
import PlaceList from "./PlaceList.vue"

const TURN = "\u202e"
const NAME = `shed${TURN}gpj`
const SEEN = "shed[U+202E]gpj"

const api = vi.hoisted(() => ({ list: vi.fn(), containers: vi.fn(), check: vi.fn() }))
vi.mock("@/state/places/placesApi", () => ({ placesAPI: api }))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key, given = {}) => [key, ...Object.values(given)].join(" ") }),
}))

/** All that a user can read or hear of it. */
const shown = (page) =>
  [
    page.text(),
    ...page
      .findAll("[title], [aria-label]")
      .flatMap((one) => [one.attributes("title"), one.attributes("aria-label")]),
  ].join("\n")

beforeEach(() => {
  setActivePinia(createPinia())
  const place = { name: NAME, kind: "ssh", base: `ssh://dev@${NAME}`, folder: `/w${TURN}` }
  api.list.mockResolvedValue({ places: [place], callers: [], may_change: true, image: "debian" })
  api.containers.mockResolvedValue({
    containers: [{ name: NAME, image: `img${TURN}`, running: true }],
    code: "",
    problem: "",
  })
  const reason = { code: "closed", message: "", host: "h" }
  api.check.mockResolvedValue({ ok: false, place: { label: "h" }, reason })
})

it("shows the signs in the name of a place, and chooses the place itself", async () => {
  const page = mount(PlaceList, { props: { stays: true } })
  await flushPromises()
  expect(shown(page)).toContain(SEEN)
  expect(shown(page)).toContain("/w[U+202E]")
  expect(shown(page)).not.toContain(TURN)
  await page.findAll("[role=radio]")[1].trigger("click")
  expect(page.emitted("chosen")[0][0]).toMatchObject({ place: NAME, folder: `/w${TURN}` })
})

it("shows them in the list of containers, and tries the container itself", async () => {
  const page = mount(AddContainer)
  await flushPromises()
  expect(shown(page)).toContain(SEEN)
  expect(shown(page)).toContain("img[U+202E]")
  expect(shown(page)).not.toContain(TURN)
  await page.find("[role=radio]").trigger("click")
  expect(api.check.mock.calls[0][0]).toContain(NAME)
})

const check = (told) => ({ told: { place: { label: NAME }, ...told } })
const lost = { code: "closed", message: "", detail: `bye${TURN}` }
const at = { label: NAME, text: `${NAME}:/w`, folder: `/w${TURN}`, state: "lost", reason: lost }

it.each([
  ["the key of a new server", PlaceCheck, check({ reason: { key: `ab${TURN}`, host: NAME } })],
  ["the words of a server", PlaceCheck, check({ reason: lost })],
  [
    "a folder that is missing",
    PlaceCheck,
    check({ ok: true, about: { system: NAME, user: "u", folder: { path: `/w${TURN}` } } }),
  ],
  ["where the open creature works", PlaceLine, { creature: { works_at: at } }],
])("shows them in %s", async (_, what, props) => {
  const page = mount(what, { props })
  const more = page.find("[data-test=place-raw]")
  if (more.exists()) await more.trigger("click")
  expect(shown(page)).toContain("[U+202E]")
  expect(shown(page)).not.toContain(TURN)
})
