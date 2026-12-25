import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import BudForm from "./BudForm.vue"

const TABLE = "## Plan\n\n| Line | Stops |\n|---|---|\n| **North** | 6 |"
const UI = '<ui title="Pick"><button>Go</button></ui>'

describe("what the second one knows", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it.each([
    [{ turn: 3, answer: TABLE }, "Everything up to this answer: “Plan Line Stops North 6”"],
    [{ turn: 3, answer: `Which? ${UI}` }, "Everything up to this answer: “Which? [inline UI]”"],
    [{ turn: 3, answer: "" }, "Everything up to this answer"],
    [{ turn: 0, answer: "" }, "Everything up to now, with the same settings and notes"],
  ])("is told of %j", (asked, told) => {
    const form = { name: "ann-2", folder: "own", task: "", word: "" }
    const props = {
      before: { same_folder: "" },
      asked: { name: "ann", ...asked },
      modelValue: form,
    }
    const wrapper = mount(BudForm, { props })
    expect(wrapper.get("[data-test=bud-knows]").text()).toBe(told)
  })
})
