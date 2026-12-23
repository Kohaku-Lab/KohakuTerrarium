// Shared link strings for the host-neutral opener (``chat.link.*``).
//
// Kept as one small table merged into each locale by ``./index.js`` so the
// supported dictionaries carry genuine link text instead of falling back to a
// hardcoded English string. Only messages shown after a user clicks a link
// live here: the failure the Host reports, which the opener
// (``platformLink.js``) surfaces verbatim, and the ``sandbox:`` link notices of
// ``externalLinks.js``. The English value is also the fallback for a partially
// translated locale.
export default {
  en: {
    "chat.link.openFailed": "Could not open link",
    "chat.link.unavailable": "Link unavailable",
    "chat.link.sandboxDesktopOnly":
      "This file is in the creature's local sandbox. Open it from the desktop app.",
    "chat.link.sandboxOpenFailed":
      "Could not open this file. Only existing HTML, PDF, image, text, Markdown, CSV and JSON files in /mnt/data can be opened.",
  },
  "zh-CN": {
    "chat.link.openFailed": "无法打开链接",
    "chat.link.unavailable": "链接不可用",
    "chat.link.sandboxDesktopOnly": "此文件位于生物的本地沙盒中，请在桌面应用中打开。",
    "chat.link.sandboxOpenFailed":
      "无法打开此文件。仅能打开 /mnt/data 中已存在的 HTML、PDF、图片、文本、Markdown、CSV 和 JSON 文件。",
  },
  "zh-TW": {
    "chat.link.openFailed": "無法開啟連結",
    "chat.link.unavailable": "連結無法使用",
    "chat.link.sandboxDesktopOnly": "此檔案位於生物的本機沙盒中，請在桌面應用程式中開啟。",
    "chat.link.sandboxOpenFailed":
      "無法開啟此檔案。僅能開啟 /mnt/data 中已存在的 HTML、PDF、圖片、文字、Markdown、CSV 與 JSON 檔案。",
  },
  ja: {
    "chat.link.openFailed": "リンクを開けませんでした",
    "chat.link.unavailable": "リンクを使えません",
    "chat.link.sandboxDesktopOnly":
      "このファイルはクリーチャーのローカルサンドボックスにあります。デスクトップアプリから開いてください。",
    "chat.link.sandboxOpenFailed":
      "このファイルを開けませんでした。開けるのは、/mnt/data にある HTML、PDF、画像、テキスト、Markdown、CSV、JSON のファイルだけです。",
  },
  ko: {
    "chat.link.openFailed": "링크를 열지 못했습니다",
    "chat.link.unavailable": "링크를 사용할 수 없습니다",
    "chat.link.sandboxDesktopOnly":
      "이 파일은 크리처의 로컬 샌드박스에 있습니다. 데스크톱 앱에서 여세요.",
    "chat.link.sandboxOpenFailed":
      "이 파일을 열지 못했습니다. /mnt/data에 있는 HTML, PDF, 이미지, 텍스트, Markdown, CSV, JSON 파일만 열 수 있습니다.",
  },
  de: {
    "chat.link.openFailed": "Der Link ließ sich nicht öffnen",
    "chat.link.unavailable": "Link nicht verfügbar",
    "chat.link.sandboxDesktopOnly":
      "Diese Datei liegt in der lokalen Sandbox der Kreatur. Öffne sie in der Desktop-App.",
    "chat.link.sandboxOpenFailed":
      "Diese Datei ließ sich nicht öffnen. Öffnen lassen sich nur vorhandene HTML-, PDF-, Bild-, Text-, Markdown-, CSV- und JSON-Dateien in /mnt/data.",
  },
}
