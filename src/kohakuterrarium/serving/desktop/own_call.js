/*
 * Whether a call that reached the window came from a page of KT: gives NONCE for yes.
 *
 * It runs in the page on top, whatever that is by now, so until the address is known to be that
 * of KT it uses nothing a page can replace: `location`, comparisons and single characters.
 * pywebview notes each call of the page under its number; nothing else can write there.
 */
;(function () {
  "use strict"
  if (location.origin !== __HOME__) return ""
  var path = location.pathname
  // What the server sends from /api/ and /ws/ is a file or an answer, not the page of KT.
  if (path[1] === "a" && path[2] === "p" && path[3] === "i" && path[4] === "/") return ""
  if (path[1] === "w" && path[2] === "s" && path[3] === "/") return ""
  var calls = window.pywebview && window.pywebview._returnValuesCallbacks
  var has = Object.prototype.hasOwnProperty
  if (!calls || !has.call(calls, __NAME__) || !has.call(calls[__NAME__], __ID__)) return ""
  return __NONCE__
})()
