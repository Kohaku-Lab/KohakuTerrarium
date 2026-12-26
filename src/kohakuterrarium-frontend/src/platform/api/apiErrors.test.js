// @vitest-environment node
import { describe, expect, it } from "vitest"

import { apiErrorDetail } from "./apiErrors"

function requestError(detail, message = "Request failed with status code 409") {
  return Object.assign(new Error(message), { response: { status: 409, data: { detail } } })
}

describe("apiErrorDetail", () => {
  it("prefers a string backend detail over the client's status text", () => {
    expect(apiErrorDetail(requestError("harness owns this conversation"))).toBe(
      "harness owns this conversation",
    )
  })

  it("unwraps an object detail via message/error/code only when non-empty strings", () => {
    expect(apiErrorDetail(requestError({ message: "conflict" }))).toBe("conflict")
    expect(apiErrorDetail(requestError({ error: "stale branch" }))).toBe("stale branch")
    expect(apiErrorDetail(requestError({ code: "E_HISTORY" }))).toBe("E_HISTORY")
    // Never "[object Object]": unusable fields fall back to the error text.
    expect(apiErrorDetail(requestError({ message: 42 }))).toBe(
      "Request failed with status code 409",
    )
    expect(apiErrorDetail(requestError({ message: "" }))).toBe(
      "Request failed with status code 409",
    )
    expect(apiErrorDetail(requestError({}))).toBe("Request failed with status code 409")
    expect(apiErrorDetail(requestError({ loc: ["body"], type: "missing" }))).toBe(
      "Request failed with status code 409",
    )
  })

  it("joins FastAPI 422 validation msgs and skips non-string entries", () => {
    const detail = [
      { loc: ["body", "content"], msg: "Field required", type: "missing" },
      { loc: ["body", "turn_index"], msg: "Input should be a valid integer", type: "int_parsing" },
      { loc: ["body"], type: "value_error" },
    ]
    expect(apiErrorDetail(requestError(detail))).toBe(
      "Field required; Input should be a valid integer",
    )
    expect(apiErrorDetail(requestError([]))).toBe("Request failed with status code 409")
  })

  it("falls back to the thrown error's message without a detail", () => {
    expect(apiErrorDetail(new Error("Request failed with status code 500"))).toBe(
      "Request failed with status code 500",
    )
    expect(apiErrorDetail(requestError(null))).toBe("Request failed with status code 409")
    expect(apiErrorDetail(requestError(""))).toBe("Request failed with status code 409")
  })

  it("handles plain strings and non-error values", () => {
    expect(apiErrorDetail("plain rejection")).toBe("plain rejection")
    expect(apiErrorDetail(undefined)).toBe("Request failed")
    expect(apiErrorDetail(null)).toBe("Request failed")
    expect(apiErrorDetail(null, "Branch operation failed")).toBe("Branch operation failed")
    expect(apiErrorDetail({}, "Branch operation failed")).toBe("Branch operation failed")
  })
})
