// @vitest-environment node
import { describe, expect, it } from "vitest"

import { filesElsewhere, rootOf, withAddresses } from "./namedFiles.js"
import { onDisk } from "./onDisk.js"

const base = "http://kt.test/api/files/beside/key/"
const windows = { base, own: "sub/index.html", root: "D:/My films/" }
const linux = { base, own: "index.html", root: "/home/me/films/" }

describe("a file named by its place on the disk", () => {
  it.each([
    [windows, "file:///D:/My%20films/a%231.mp4", "a%231.mp4"],
    [windows, "file:///d:/my films/x/a b.mp4#t=5", "x/a%20b.mp4#t=5"],
    [windows, "D:\\My films\\x\\a.mp4", "x/a.mp4"],
    [windows, "D:\\\\My films\\\\a.mp4", "a.mp4"],
    [windows, "/My films/a.mp4", "a.mp4"],
    [windows, "../a.mp4", "a.mp4"],
    [windows, "a.mp4", "sub/a.mp4"],
    [windows, "D:/My films/../secret.mp4", null],
    [windows, "D:/My films 2/a.mp4", null],
    [windows, "../../secret.mp4", null],
    [windows, "https://x.test/My films/a.mp4", null],
    [windows, "//x.test/a.mp4", null],
    [windows, "data:video/mp4,D:/My films/a.mp4", null],
    [linux, "file:///home/me/films/影片.mp4", "%E5%BD%B1%E7%89%87.mp4"],
    [linux, "/home/me/films/a.mp4", "a.mp4"],
    [linux, "/home/me/Films/a.mp4", null],
    [linux, "/assets/app.js", null],
    [{ ...linux, elsewhere: { "/srv/a.mp4": "~1/a.mp4" } }, "file:///srv/a.mp4", "~1/a.mp4"],
    [{ base, own: "index.html" }, "/home/me/films/a.mp4", null],
  ])("%o: %s loads from %s", (folder, address, name) => {
    expect(onDisk(globalThis, folder).addressOf(address)).toBe(name && base + name)
  })
})

describe("the text of a page", () => {
  it("gives the files elsewhere that stand in it whole", () => {
    const page = `<video src="E:/cut/rough (1).mp4"></video><img src=../../a.png>
      <a href="https://x.test/a.html">x</a><script src="/lib/x.js"></script>
      <style>i { background: url(file:///E:/b.png) }</style><p>E:/in/text.png</p>
      <script>play("E:\\\\s\\\\1.wav"); play("E:/s/" + n + ".wav"); load(\`E:/\${n}.wav\`)</script>`
    expect(filesElsewhere(page, onDisk(globalThis, windows)).sort()).toEqual([
      "D:/a.png",
      "D:/lib/x.js",
      "E:/b.png",
      "E:/cut/rough (1).mp4",
      "E:/s/1.wav",
    ])
  })

  it("has addresses only where something loads", () => {
    const page = `<p>D:/My films/a.mp4</p><video src='D:/My films/a.mp4' poster="b.png"></video>
      <img src=/other.png><i style="background: url('file:///D:/My films/b.png')">\n</i>`
    expect(withAddresses(page, onDisk(globalThis, windows))).toBe(
      page.replace("='D:/My films/a.mp4'", `='${base}a.mp4'`).replace(/file:.*b/, `${base}b`),
    )
  })

  it.each([
    ["D:\\films\\sub\\a.html", "sub/a.html", "D:/films/"],
    ["/srv/a.html", "a.html", "/srv/"],
    ["films/a.html", "a.html", ""],
    ["/srv/b.html", "a.html", ""],
  ])("of %s, below its folder %s, lies in %s", (whole, own, root) => {
    expect(rootOf(whole, own)).toBe(root)
  })
})
