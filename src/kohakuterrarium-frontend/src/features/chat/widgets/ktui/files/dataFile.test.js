// @vitest-environment node
import { describe, expect, it } from "vitest"

import { MAX_CHART_POINTS, chartData, parseDataFile, pickColumns } from "./dataFile.js"

describe("data files", () => {
  it("reads CSV with quotes, line breaks, CRLF, a BOM and typed numbers", () => {
    const text =
      '\uFEFFname, qty,code,note\r\n"Tea, green",3.5,007,"say ""hi""\nthere"\r\nCake,-2e3,12345678901234567890,\r\n'
    expect(parseDataFile(text, "a.csv")).toEqual({
      columns: ["name", "qty", "code", "note"],
      rows: [
        ["Tea, green", 3.5, "007", 'say "hi"\nthere'],
        ["Cake", -2000, "12345678901234567890", ""],
      ],
    })
  })

  it("finds the separator, keeps short rows and names extra cells", () => {
    expect(parseDataFile("a;b\n1;2\n", "x.csv").rows).toEqual([[1, 2]])
    expect(parseDataFile("a\tb\n1\t2,5\n", "x.tsv").rows).toEqual([[1, "2,5"]])
    expect(parseDataFile("a,b\n1\n1,2,3", "x.csv")).toEqual({
      columns: ["a", "b", "column 3"],
      rows: [[1], [1, 2, 3]],
    })
    expect(parseDataFile("", "x.csv")).toEqual({ columns: [], rows: [] })
  })

  it("reads the JSON shapes and JSON Lines", () => {
    const wanted = {
      columns: ["a", "b"],
      rows: [
        [1, "x"],
        [2, null],
      ],
    }
    const forms = [
      [[{ a: 1, b: "x" }, { a: 2 }], "x.json"],
      [
        [
          ["a", "b"],
          [1, "x"],
          [2, null],
        ],
        "x.json",
      ],
      [wanted, "x.json"],
      [{ a: [1, 2], b: ["x"] }, "x.json"],
    ]
    for (const [data, path] of forms)
      expect(parseDataFile(JSON.stringify(data), path)).toEqual(wanted)
    expect(parseDataFile('{"a":1,"b":"x"}\n\n{"a":2}\n', "x.jsonl")).toEqual(wanted)
    expect(parseDataFile("[1, 2]", "x.json")).toEqual({ columns: ["value"], rows: [[1], [2]] })
  })

  it("answers null for what holds no table", () => {
    expect(parseDataFile("{oops", "x.json")).toBeNull()
    expect(parseDataFile('{"name": "x"}', "x.json")).toBeNull()
    expect(parseDataFile('"text"', "x.json")).toBeNull()
    expect(parseDataFile("a,b\n1,2", "x.py")).toBeNull()
  })

  it("takes prototype names as plain columns", () => {
    const data = parseDataFile('[{"__proto__": 1, "toString": 2}, {}]', "x.json")
    expect(data).toEqual({
      columns: ["__proto__", "toString"],
      rows: [
        [1, 2],
        [null, null],
      ],
    })
    expect({}.polluted).toBeUndefined()
  })

  it("picks columns by name and names the one that is missing", () => {
    const data = { columns: ["a", "b"], rows: [[1, 2], [3]] }
    expect(pickColumns(data, ["b", "a"])).toEqual({
      rows: [
        [2, 1],
        [null, 3],
      ],
      missing: "",
    })
    expect(pickColumns(data, ["a", "c"])).toEqual({ rows: [], missing: "c" })
  })

  it("turns columns into labels and series", () => {
    const data = {
      columns: ["month", "note", "sales", "returns"],
      rows: [
        ["Jan", "ok", 3, 1],
        ["Feb", "", 5, 2],
      ],
    }
    expect(chartData(data, "bar")).toEqual({
      labels: ["Jan", "Feb"],
      series: [
        { name: "sales", data: [3, 5] },
        { name: "returns", data: [1, 2] },
      ],
      missing: "",
    })
    expect(chartData(data, "scatter", { x: "sales", y: ["returns"] }).series).toEqual([
      {
        name: "returns",
        data: [
          [3, 1],
          [5, 2],
        ],
      },
    ])
    expect(chartData(data, "bar", { x: "week" }).missing).toBe("week")
    const long = { columns: ["i", "v"], rows: Array.from({ length: 5000 }, (_, i) => [i, i]) }
    expect(chartData(long, "line").series[0].data).toHaveLength(MAX_CHART_POINTS)
  })
})
