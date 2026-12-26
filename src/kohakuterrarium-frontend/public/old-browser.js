/*
 * What someone reads who opens KohakuTerrarium in a browser that is too old for its page.
 *
 * index.html loads this file only there. It is JavaScript of 2009 and stands alone, because
 * nothing of the page may run in such a browser. The words lie over the page; once there is a
 * page below them, a button leads to it.
 */
;(function () {
  var KEPT = "kt.old-browser"
  var WAIT_MS = 10000
  var WORDS = {
    en: [
      "This browser is too old to show KohakuTerrarium.",
      "Update the browser. On an iPhone or iPad, update the system. Or open this address in a newer browser or on another device.",
      "Try it anyway",
    ],
    "zh-TW": [
      "這個瀏覽器版本太舊，沒辦法顯示 KohakuTerrarium。",
      "請更新瀏覽器；iPhone 或 iPad 則要更新系統。也可以改用比較新的瀏覽器，或換一台裝置打開這個網址。",
      "還是試試看",
    ],
    "zh-CN": [
      "这个浏览器版本太旧，显示不了 KohakuTerrarium。",
      "请更新浏览器；iPhone 或 iPad 需要更新系统。也可以换一个新一点的浏览器，或换一台设备打开这个网址。",
      "还是试试看",
    ],
    ja: [
      "このブラウザは古すぎて、KohakuTerrarium を表示できません。",
      "ブラウザを更新してください（iPhone と iPad ではシステムを更新します）。または、新しいブラウザか別の端末でこのアドレスを開いてください。",
      "それでも試す",
    ],
    de: [
      "Dieser Browser ist zu alt, um KohakuTerrarium anzuzeigen.",
      "Aktualisiere den Browser, auf iPhone und iPad das System. Oder öffne diese Adresse in einem neueren Browser oder auf einem anderen Gerät.",
      "Trotzdem versuchen",
    ],
    ko: [
      "이 브라우저는 너무 오래되어 KohakuTerrarium을 표시할 수 없습니다.",
      "브라우저를 업데이트해 주세요. iPhone과 iPad에서는 시스템을 업데이트해야 합니다. 또는 더 새로운 브라우저나 다른 기기에서 이 주소를 열어 주세요.",
      "그래도 열어 보기",
    ],
  }

  function kept(key) {
    try {
      return localStorage.getItem(key) || ""
    } catch (e) {
      return ""
    }
  }

  /** The language that was chosen for the page, or the first of the browser that it has. */
  function language() {
    var chosen = kept("kt-locale") || kept("kt.locale.browser")
    if (WORDS[chosen]) return chosen
    var tags = navigator.languages || [navigator.language || "en"]
    for (var i = 0; i < tags.length; i++) {
      if (/^zh\b/i.test(tags[i])) return /^zh-(hant|tw|hk|mo)\b/i.test(tags[i]) ? "zh-TW" : "zh-CN"
      var primary = tags[i].toLowerCase().split("-")[0]
      if (WORDS[primary]) return primary
    }
    return "en"
  }

  function isDark() {
    var theme = kept("theme")
    if (theme === "dark" || theme === "light") return theme === "dark"
    return !!window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches
  }

  function hasPage() {
    var app = document.getElementById("app")
    return !!app && !!app.firstChild
  }

  function add(parent, tag, text, style) {
    var element = document.createElement(tag)
    element.style.cssText = style
    if (text) element.appendChild(document.createTextNode(text))
    parent.appendChild(element)
    return element
  }

  function show() {
    var words = WORDS[language()]
    var dark = isDark()
    var ground = add(
      document.body,
      "div",
      "",
      "position:fixed;top:0;right:0;bottom:0;left:0;z-index:2147483647;overflow:auto;" +
        "font:16px/1.6 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;" +
        (dark ? "background:#1a1816;color:#f3efe9" : "background:#f2eee8;color:#24211d")
    )
    ground.setAttribute("role", "alert")
    ground.setAttribute("lang", language())
    var box = add(ground, "div", "", "max-width:34em;margin:0 auto;padding:15vh 24px 24px")
    add(box, "p", words[0], "margin:0 0 8px;font-size:20px;line-height:1.4;font-weight:600")
    add(box, "p", words[1], "margin:0 0 24px;color:" + (dark ? "#d6d0c8" : "#4a4540"))

    var timer = setInterval(function () {
      if (!hasPage()) return
      clearInterval(timer)
      var button = add(
        box,
        "button",
        words[2],
        "padding:10px 16px;border:0;border-radius:8px;background:#5a4fcf;color:#fff;" +
          "font:inherit;cursor:pointer"
      )
      button.onclick = function () {
        try {
          localStorage.setItem(KEPT, navigator.userAgent)
        } catch (e) {
          // Asked again at the next visit.
        }
        document.body.removeChild(ground)
      }
    }, 250)
  }

  function begin() {
    // Who went on once with this very browser reads it again only when no page comes.
    if (kept(KEPT) !== navigator.userAgent) return show()
    setTimeout(function () {
      if (!hasPage()) show()
    }, WAIT_MS)
  }

  if (document.body) begin()
  else document.addEventListener("DOMContentLoaded", begin)
})()
