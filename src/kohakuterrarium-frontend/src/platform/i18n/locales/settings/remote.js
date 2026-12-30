/** Using this computer's KT from another device: the switch, pairing, and devices. */
export default {
  en: {
    "settings.section.remote": "Phone and remote",
    "settings.desc.remote":
      "Use the KT on this computer from your phone, or let an agent such as ChatGPT use this computer.",
    "remote.ways.title": "How other devices reach this computer",
    "remote.ways.hint":
      "Closed until you open them; several can be open at the same time. What you opened opens again by itself when KT restarts, until you close it. Only a temporary address does not.",
    "remote.cutOff": "This device is cut off now, until the address is opened again.",
    "remote.state.openHere":
      "Open, and this device came in here. If you close it, this device is cut off until somebody opens it again.",
    "remote.state.waiting": "Not reachable at the moment. KT tries again by itself.",
    "remote.reason.library_unfit": "{detail}",
    "remote.reason.open_elsewhere": "Another KT on this computer has this address open.",
    "remote.shared":
      "kt mcp-serve has this address open too, so whoever comes in may reach either of the two. To stop that one, run: {command}",
    "remote.shared.ngrok":
      "kt mcp-serve has this address open too, and ngrok leads it to only one of the two. To stop that one, run: {command}",
    "remote.reason.tunnel_ended": "Closed: the tunnel program ended. Open it again.",
    "remote.devices.hint":
      "A device stays paired until you remove it. A removed device is cut off at once and has to pair again.",
    "remote.device.unused": "Not used for 90 days. Remove it if you no longer have it.",
    "remote.kept":
      "A paired device can do everything you do here, the terminal included. It can also allow a new device.",
    "remote.self.hint": "It can do everything you do at the computer.",
    "remote.pair.compareThere":
      "The new device shows a number. Compare it and allow the device at the computer KT runs on, or on a paired device.",
    "remote.public.title": "Your own tunnel or proxy",
    "remote.public.refused": "Refused: a request through {name}",
    "remote.public.unnamed": "a tunnel",
    "remote.public.refusedHint":
      "KT has no login, so anybody who knows the address could run commands on this computer. If your own tunnel or proxy already checks who gets in, let them through.",
    "remote.public.letIn": "Let in: {name}",
    "remote.public.letInHint":
      "Whoever opens KT at this address can use it and run commands on this computer, so your own proxy has to check who that is.",
    "remote.public.websites":
      "Websites open in a browser that know the address are then let in too.",
    "remote.public.allow": "I protect it myself",
    "remote.public.allowed": "Requests through your own tunnel or proxy are let through",
    "remote.public.refuse": "Refuse again",
    "remote.way.home": "Home network",
    "remote.way.home.hint":
      "For devices on the same network. It is not encrypted, so use it only on a network you trust.",
    "remote.quickStays":
      "After Close, a device that has another address here too stays paired until you remove it. One that knows only this address has to pair again.",
    "remote.way.cloudflare_quick": "Temporary Cloudflare address",
    "remote.way.cloudflare_quick.hint":
      "From anywhere, without an account. The address is new each time. Everything passes through Cloudflare, which can read it, and Cloudflare does not promise that it keeps working.",
    "remote.download": "Download",
    "remote.download.about":
      "KT downloads {name}, a program by Cloudflare, from {source} ({size} MB). Cloudflare's terms apply: cloudflare.com/website-terms",
    "remote.download.progress": "Downloading… {done} of {size} MB",
    "remote.way.cloudflare_fixed": "Your own domain at Cloudflare",
    "remote.way.cloudflare_fixed.hint":
      "From anywhere, at an address you choose once. Needs a free Cloudflare account that manages a domain of yours. Everything passes through Cloudflare, which can read it.",
    "remote.way.ngrok": "ngrok",
    "remote.way.ngrok.hint":
      "From anywhere, at the fixed address of your free ngrok account. The free plan has 20,000 requests and 1 GB a month and shows a notice on the first visit. Everything passes through ngrok, which can read it.",
    "remote.setup.start": "Set up",
    "remote.setup.busy": "Working…",
    "remote.setup.again": "Set up again: removes this address",
    "remote.setup.againDevices": "Set up again: removes this address and its paired devices ({n})",
    "remote.setup.login.hint":
      "Log in at Cloudflare in the browser and choose your domain. The login is kept in the .cloudflared folder of your user.",
    "remote.setup.login.link": "No browser window?",
    "remote.setup.login.page": "Open the login page",
    "remote.setup.login.do": "Log in",
    "remote.setup.name.label": "Name for this computer that is not used on your domain yet",
    "remote.setup.name.do": "Create address",
    "remote.setup.key.hint": "Copy the key (authtoken) from your ngrok account:",
    "remote.setup.key.label": "Key",
    "remote.setup.key.name": "Address of a paid plan; leave empty for your free one",
    "remote.setup.key.do": "Save",
    "remote.experimental": "Experimental",
    "remote.open": "Open",
    "remote.which": "By which address",
    "remote.elsewhere.hint": "This device can come in here too, without pairing again.",
    "remote.close": "Close",
    "remote.state.opening": "Opening…",
    "remote.state.openingNew": "Opening… This takes up to a minute.",
    "remote.state.open": "Open. Only paired devices get in.",
    "remote.reason.entrance_stopped": "Closed: the entrance stopped. Open it again.",
    "remote.reason.network_changed":
      "Closed: this computer has another network address now. Open it again.",
    "remote.reason.no_network": "This computer is not connected to a network.",
    "remote.reason.program_missing":
      "Needs cloudflared, a program by Cloudflare, which is not on this computer yet.",
    "remote.reason.not_supported": "There is no cloudflared for this computer.",
    "remote.reason.fingerprint_wrong":
      "The program is not the one Cloudflare published, so it was deleted. Do not use it from another source.",
    "remote.reason.download_failed":
      "The program could not be downloaded. Check the connection and try again.",
    "remote.reason.setup_needed": "Has to be set up once.",
    "remote.reason.ngrok_missing":
      "ngrok is not installed on this computer. Get it from ngrok.com/download.",
    "remote.reason.login_failed": "The login at Cloudflare was not finished.",
    "remote.reason.name_invalid": "This is not a name like kt.example.com.",
    "remote.reason.name_taken": "Your domain already uses this name. Choose another one.",
    "remote.reason.wrong_domain":
      "The login is for another domain: {detail}. Use a name of that domain, or delete cert.pem in the .cloudflared folder and log in again.",
    "remote.reason.setup_failed": "The setup failed. The log says why.",
    "remote.reason.key_invalid": "This does not look like an ngrok key.",
    "remote.reason.key_refused": "ngrok did not accept the key ({detail}). Set it up again.",
    "remote.reason.ngrok_refused":
      "ngrok refused: {detail}. The code is explained at ngrok.com/docs/errors.",
    "remote.reason.tunnel_failed":
      "Closed: the tunnel gave no address. Try again later; the log says more.",
    "remote.reason.failed": "Could not open. The log says why.",
    "remote.pair.title": "Add a device",
    "remote.pair.qr": "QR code for the device",
    "remote.pair.scan": "Scan the code with the camera of your phone.",
    "remote.pair.compare": "The phone shows a number. Compare it here and allow the phone.",
    "remote.pair.type":
      "Or enter this code there, as KT on the home screen of an iPhone or iPad asks for it:",
    "remote.pair.link": "Or open this link on the device:",
    "remote.pair.left": "Valid for {time}, for one device.",
    "remote.pair.voided": "Too many wrong attempts. This code is no longer valid.",
    "remote.pair.another": "Each device needs its own code.",
    "remote.pair.show": "Show a code",
    "remote.devices.title": "Paired devices",
    "remote.device.unknown": "Unknown device",
    "remote.device.connected": "Connected now",
    "remote.device.used": "Last used {time}",
    "remote.device.removeNamed": "Remove {name}",
    "remote.ask.later": "You can still answer in Settings, under “Phone and remote”.",
    "remote.ask.waits": "{name} waits for your answer.",
    "remote.ask.answer": "Answer",
    "remote.ask.title": "Allow {name}?",
    "remote.ask.compare": "The device must show the same number:",
    "remote.ask.means":
      "It can then do what you do here, the terminal included. Refuse if you did not just scan a code.",
    "remote.ask.allow": "Same number, allow",
    "remote.ask.refuse": "Refuse",
    "remote.pages.title": "Pages of another KohakuTerrarium",
    "remote.pages.hint":
      "KT has no login, so it does not answer pages of websites on the internet until you allow them here. Pages on your own network are not affected.",
    "remote.pages.allow": "Allow another page",
    "remote.pages.allowHint": "For one website in one browser. The page asks for the code.",
    "remote.pages.show": "Show a code",
    "remote.pages.compareThere":
      "The page shows a number. Compare it and allow the page at the computer KT runs on, or on a paired device.",
    "remote.pages.qr": "QR code for the page",
    "remote.pages.enter": "On the other page, add this KT as a server and enter this code:",
    "remote.pages.left": "Valid for {time}, for one page.",
    "remote.pages.address": "Address of the other page, for a link and a QR code (optional)",
    "remote.pages.makeLink": "Make a link",
    "remote.pages.link": "Or scan the QR code, or open this link in that browser:",
    "remote.pages.linkHere":
      "Or open this link in a browser on this computer; other devices cannot reach this KT:",
    "remote.pages.refused": ({ name, n }) => `Refused: ${name} (${n} request${n === 1 ? "" : "s"})`,
    "remote.pages.refusedHint":
      "If this website is yours, allow it with a code. If your own proxy leads here and checks who gets in, let everything through.",
    "remote.pages.nameless": "a page without an address",
    "remote.ask.comparePage": "The page must show the same number:",
    "remote.ask.meansPage":
      "This website can then do in that browser what you do here, the terminal included. Refuse if you did not just enter the code there.",
    "remote.reason.desktop_only": "The desktop app answers no page but its own window.",
    "remote.reason.not_needed":
      "No code is needed: this KT has a login, or you protect it yourself.",
    "remote.reason.page_invalid": "This is not an address like https://kt.example.com.",
    "remote.self.title": "This device is paired as {name}",
    "remote.self.leave": "Unpair",
  },
  "zh-TW": {
    "settings.section.remote": "手機與遠端",
    "settings.desc.remote": "用手機使用這台電腦上的 KT，或讓 ChatGPT 這類 agent 使用這台電腦。",
    "remote.ways.title": "其他裝置如何連到這台電腦",
    "remote.ways.hint":
      "預設關閉，需要時再開啟，也可以同時開好幾種。開過之後，KT 每次重新啟動都會自動再開啟，直到你關閉它；只有臨時網址不會。",
    "remote.cutOff": "這個裝置現在斷線了，要等網址再打開才連得上。",
    "remote.state.openHere":
      "已開啟，這個裝置就是從這裡進來的。關閉它之後，這個裝置會斷線，要等有人再次開啟才能連上。",
    "remote.state.waiting": "目前連不到，KT 會自己再試。",
    "remote.reason.library_unfit": "{detail}",
    "remote.reason.open_elsewhere": "這台電腦上的另一個 KT 已經開啟了這個網址。",
    "remote.shared":
      "kt mcp-serve 也開著這個網址，所以 agent 或裝置可能連到兩者中的任何一個。要停止那一個，請執行：{command}",
    "remote.shared.ngrok":
      "kt mcp-serve 也開著這個網址，而 ngrok 只會把它連到兩者中的一個。要停止那一個，請執行：{command}",
    "remote.reason.tunnel_ended": "已關閉：tunnel 程式結束了，請重新打開。",
    "remote.devices.hint":
      "裝置配對後一直有效，直到你移除它。移除後它會立刻斷線，要再用就得重新配對。",
    "remote.device.unused": "90 天沒有使用。如果已經不在你手上，請移除。",
    "remote.kept": "配對過的裝置能做你在這裡能做的所有事，包括使用終端機和允許新裝置。",
    "remote.self.hint": "在電腦上能做的事它都能做。",
    "remote.pair.compareThere":
      "新裝置會顯示一組數字。請在執行 KT 的電腦或配對過的裝置上核對，並在那裡允許。",
    "remote.public.title": "你自己的 tunnel 或 proxy",
    "remote.public.refused": "已拒絕：經由 {name} 的請求",
    "remote.public.unnamed": "一條 tunnel",
    "remote.public.refusedHint":
      "KT 沒有設定登入，知道網址的人都能在這台電腦上執行指令。如果你自己的 tunnel 或 proxy 已經會檢查誰能進來，就可以放行。",
    "remote.public.letIn": "已放行的網址：{name}",
    "remote.public.letInHint":
      "網址放行後，從那裡打開 KT 的人都能使用它，也能在這台電腦上執行指令，所以誰能進來，要由你自己的 proxy 檢查。",
    "remote.public.websites": "放行後，瀏覽器裡開著的網站只要知道這個網址，也進得來。",
    "remote.public.allow": "我已自行保護",
    "remote.public.allowed": "經由你自己的 tunnel 或 proxy 的請求會放行",
    "remote.public.refuse": "改回拒絕",
    "remote.way.home": "家中網路",
    "remote.way.home.hint": "給同一個網路上的裝置使用。連線沒有加密，請只在信任的網路上使用。",
    "remote.quickStays":
      "關閉後，也能用其他網址的裝置會一直保持配對，直到你移除它；只能用這個網址的裝置要重新配對。",
    "remote.way.cloudflare_quick": "Cloudflare 臨時網址",
    "remote.way.cloudflare_quick.hint":
      "在任何地方都能用，不需要帳號。每次開啟都是新的網址。所有內容都會經過 Cloudflare，它看得到；Cloudflare 也不保證網址一直能用。",
    "remote.download": "下載",
    "remote.download.about":
      "KT 會從 {source} 下載 Cloudflare 的程式 {name}（{size} MB）。使用時適用 Cloudflare 的條款：cloudflare.com/website-terms",
    "remote.download.progress": "正在下載… {done} / {size} MB",
    "remote.way.cloudflare_fixed": "Cloudflare 上你自己的網域",
    "remote.way.cloudflare_fixed.hint":
      "在任何地方都能用，網址自己取一次就好。需要免費的 Cloudflare 帳號，而且你的網域由它管理。所有內容都會經過 Cloudflare，它看得到。",
    "remote.way.ngrok": "ngrok",
    "remote.way.ngrok.hint":
      "在任何地方都能用，網址是你免費 ngrok 帳號的固定網址。免費方案每月 20,000 個請求、1 GB，第一次開啟會先看到提醒頁。所有內容都會經過 ngrok，它看得到。",
    "remote.setup.start": "設定",
    "remote.setup.busy": "處理中…",
    "remote.setup.again": "重新設定：移除這個網址",
    "remote.setup.againDevices": "重新設定：移除這個網址和它的 {n} 台裝置",
    "remote.setup.login.hint":
      "在瀏覽器登入 Cloudflare，並選擇你的網域。登入資料會存在你使用者資料夾裡的 .cloudflared 資料夾。",
    "remote.setup.login.link": "沒有出現瀏覽器視窗？",
    "remote.setup.login.page": "開啟登入頁面",
    "remote.setup.login.do": "登入",
    "remote.setup.name.label": "這台電腦的名稱（不能和你網域上已有的重複）",
    "remote.setup.name.do": "建立網址",
    "remote.setup.key.hint": "從你的 ngrok 帳號複製金鑰（authtoken）：",
    "remote.setup.key.label": "金鑰",
    "remote.setup.key.name": "付費方案的網址；用免費網址就留空",
    "remote.setup.key.do": "儲存",
    "remote.experimental": "實驗功能",
    "remote.open": "開啟",
    "remote.which": "用哪個網址",
    "remote.elsewhere.hint": "這個裝置也能從這裡進來，不用再配對。",
    "remote.close": "關閉",
    "remote.state.opening": "正在開啟…",
    "remote.state.openingNew": "正在開啟…最多要一分鐘。",
    "remote.state.open": "已開啟，只有配對過的裝置能進來。",
    "remote.reason.entrance_stopped": "已關閉：入口停止了，請重新開啟。",
    "remote.reason.network_changed": "已關閉：這台電腦的網路位址變了，請重新開啟。",
    "remote.reason.no_network": "這台電腦沒有連上網路。",
    "remote.reason.program_missing": "需要 Cloudflare 的程式 cloudflared，這台電腦上還沒有。",
    "remote.reason.not_supported": "這台電腦沒有可用的 cloudflared。",
    "remote.reason.fingerprint_wrong":
      "這個程式和 Cloudflare 公布的不同，已經刪除。請不要從其他來源取得。",
    "remote.reason.download_failed": "無法下載程式，請檢查網路後再試一次。",
    "remote.reason.setup_needed": "需要先設定一次。",
    "remote.reason.ngrok_missing": "這台電腦沒有安裝 ngrok，請到 ngrok.com/download 下載。",
    "remote.reason.login_failed": "Cloudflare 的登入沒有完成。",
    "remote.reason.name_invalid": "名稱格式不對，應該像 kt.example.com。",
    "remote.reason.name_taken": "你的網域已經用了這個名稱，請換一個。",
    "remote.reason.wrong_domain":
      "登入的是另一個網域：{detail}。請用那個網域的名稱，或刪除 .cloudflared 資料夾裡的 cert.pem 再重新登入。",
    "remote.reason.setup_failed": "設定失敗，原因看 log。",
    "remote.reason.key_invalid": "這看起來不是 ngrok 的金鑰。",
    "remote.reason.key_refused": "ngrok 不接受這個金鑰（{detail}），請重新設定。",
    "remote.reason.ngrok_refused":
      "ngrok 拒絕了：{detail}。錯誤代碼的說明在 ngrok.com/docs/errors。",
    "remote.reason.tunnel_failed": "已關閉：tunnel 沒給網址。請晚點再試，詳情看 log。",
    "remote.reason.failed": "打不開，原因看 log。",
    "remote.pair.title": "加入裝置",
    "remote.pair.qr": "給裝置掃描的 QR code",
    "remote.pair.scan": "用手機的相機掃描 QR code。",
    "remote.pair.compare": "手機會顯示一組數字，在這裡核對後允許手機。",
    "remote.pair.type": "或在裝置上輸入這個代碼（iPhone 或 iPad 主畫面上的 KT 會要求輸入）：",
    "remote.pair.link": "或在裝置上開啟這個連結：",
    "remote.pair.left": "{time} 內有效，只能用於一台裝置。",
    "remote.pair.voided": "輸入錯誤太多次，這個 QR code 已經失效。",
    "remote.pair.another": "每台裝置都需要自己的 QR code。",
    "remote.pair.show": "顯示 QR code",
    "remote.devices.title": "已配對的裝置",
    "remote.device.unknown": "未知的裝置",
    "remote.device.connected": "目前已連線",
    "remote.device.used": "上次使用：{time}",
    "remote.device.removeNamed": "移除 {name}",
    "remote.ask.later": "之後仍可到設定的「手機與遠端」回答。",
    "remote.ask.waits": "{name} 正在等你回答。",
    "remote.ask.answer": "回答",
    "remote.ask.title": "允許 {name}？",
    "remote.ask.compare": "裝置上必須顯示相同的數字：",
    "remote.ask.means":
      "允許後，它能做你在這裡能做的事，包括使用終端機。如果你剛才沒有掃描 QR code，請拒絕。",
    "remote.ask.allow": "數字相同，允許",
    "remote.ask.refuse": "拒絕",
    "remote.pages.title": "其他 KohakuTerrarium 的網頁",
    "remote.pages.hint":
      "KT 沒有設定登入，所以在你允許之前，不會回應網際網路上的網頁。你自己網路上的網頁不受影響。",
    "remote.pages.allow": "允許另一個網頁",
    "remote.pages.allowHint": "只對一個瀏覽器裡的一個網站有效。那個網頁會要求輸入代碼。",
    "remote.pages.show": "顯示代碼",
    "remote.pages.compareThere":
      "那個網頁會顯示一組數字。請在執行 KT 的電腦或配對過的裝置上核對，並在那裡允許。",
    "remote.pages.qr": "給網頁用的 QR code",
    "remote.pages.enter": "在另一個網頁把這個 KT 新增為伺服器，然後輸入這個代碼：",
    "remote.pages.left": "{time} 內有效，只能用於一個網頁。",
    "remote.pages.address": "另一個網頁的網址，用來產生連結和 QR code（可不填）",
    "remote.pages.makeLink": "產生連結",
    "remote.pages.link": "或掃描 QR code，或在那個瀏覽器打開這個連結：",
    "remote.pages.linkHere": "或在這台電腦的瀏覽器打開這個連結；其他裝置連不到這個 KT：",
    "remote.pages.refused": "已拒絕：{name}（{n} 個請求）",
    "remote.pages.refusedHint":
      "如果這是你自己的網站，用代碼允許它。如果請求是從你自己的 proxy 進來、而且 proxy 會檢查誰能進來，就可以全部放行。",
    "remote.pages.nameless": "沒有網址的網頁",
    "remote.ask.comparePage": "那個網頁上必須顯示相同的數字：",
    "remote.ask.meansPage":
      "允許後，這個網站在那個瀏覽器裡能做你在這裡能做的事，包括使用終端機。如果你剛才沒有在那裡輸入代碼，請拒絕。",
    "remote.reason.desktop_only": "桌面版只回應自己的視窗。",
    "remote.reason.not_needed": "不需要代碼：這個 KT 已設定登入，或由你自己保護。",
    "remote.reason.page_invalid": "網址格式不對，應該像 https://kt.example.com 這樣。",
    "remote.self.title": "這台裝置已配對為 {name}",
    "remote.self.leave": "解除配對",
  },
  "zh-CN": {
    "settings.section.remote": "手机与远程",
    "settings.desc.remote": "用手机使用这台电脑上的 KT，或让 ChatGPT 这类 Agent 使用这台电脑。",
    "remote.ways.title": "其他设备如何连到这台电脑",
    "remote.ways.hint":
      "默认关闭，需要时再打开，也可以同时打开几种。打开过之后，KT 每次重启都会自动再打开，直到你关闭它；只有临时网址不会。",
    "remote.cutOff": "这个设备已经断开，要等网址再次打开才能连上。",
    "remote.state.openHere":
      "已打开，这个设备就是从这里进来的。关闭它之后，这个设备会断开，要等有人再次打开才能连上。",
    "remote.state.waiting": "现在连不上，KT 会自己重试。",
    "remote.reason.library_unfit": "{detail}",
    "remote.reason.open_elsewhere": "这台电脑上的另一个 KT 已经打开了这个网址。",
    "remote.shared":
      "kt mcp-serve 也开着这个网址，所以 Agent 或设备可能连到两者中的任何一个。要停止那一个，请执行：{command}",
    "remote.shared.ngrok":
      "kt mcp-serve 也开着这个网址，而 ngrok 只会把它连到两者中的一个。要停止那一个，请执行：{command}",
    "remote.reason.tunnel_ended": "已关闭：隧道程序结束了，请重新打开。",
    "remote.devices.hint":
      "设备配对后一直有效，直到你移除它。移除后它会立刻断开，要再用就得重新配对。",
    "remote.device.unused": "90 天没有使用。如果已经不在你手上，请移除。",
    "remote.kept": "配对过的设备能做你在这里能做的所有事，包括使用终端和允许新设备。",
    "remote.self.hint": "在电脑上能做的事它都能做。",
    "remote.pair.compareThere":
      "新设备会显示一组数字。请在运行 KT 的电脑或配对过的设备上核对，并在那里允许。",
    "remote.public.title": "你自己的隧道或反向代理",
    "remote.public.refused": "已拒绝：经由 {name} 的请求",
    "remote.public.unnamed": "隧道",
    "remote.public.refusedHint":
      "KT 没有设置登录，知道网址的人都能在这台电脑上执行命令。如果你自己的隧道或反向代理已经会检查谁能进来，就可以放行。",
    "remote.public.letIn": "已放行的网址：{name}",
    "remote.public.letInHint":
      "网址放行后，从那里打开 KT 的人都能使用它，也能在这台电脑上执行命令，所以谁能进来，要由你自己的反向代理检查。",
    "remote.public.websites": "放行后，浏览器里开着的网站只要知道这个网址，也进得来。",
    "remote.public.allow": "我已自行保护",
    "remote.public.allowed": "经由你自己的隧道或反向代理的请求会放行",
    "remote.public.refuse": "改回拒绝",
    "remote.way.home": "家庭网络",
    "remote.way.home.hint": "给同一个网络上的设备使用。连接没有加密，请只在信任的网络上使用。",
    "remote.quickStays":
      "关闭后，也能用其他网址的设备会一直保持配对，直到你移除它；只能用这个网址的设备要重新配对。",
    "remote.way.cloudflare_quick": "Cloudflare 临时网址",
    "remote.way.cloudflare_quick.hint":
      "在任何地方都能用，不需要账号。每次打开都是新的网址。所有内容都会经过 Cloudflare，它看得到；Cloudflare 也不保证网址一直能用。",
    "remote.download": "下载",
    "remote.download.about":
      "KT 会从 {source} 下载 Cloudflare 的程序 {name}（{size} MB）。使用时适用 Cloudflare 的条款：cloudflare.com/website-terms",
    "remote.download.progress": "正在下载… {done} / {size} MB",
    "remote.way.cloudflare_fixed": "Cloudflare 上你自己的域名",
    "remote.way.cloudflare_fixed.hint":
      "在任何地方都能用，网址自己取一次就好。需要免费的 Cloudflare 账号，而且你的域名由它管理。所有内容都会经过 Cloudflare，它看得到。",
    "remote.way.ngrok": "ngrok",
    "remote.way.ngrok.hint":
      "在任何地方都能用，网址是你免费 ngrok 账号的固定网址。免费方案每月 20,000 个请求、1 GB，第一次打开会先看到提醒页。所有内容都会经过 ngrok，它看得到。",
    "remote.setup.start": "设置",
    "remote.setup.busy": "处理中…",
    "remote.setup.again": "重新设置：移除这个网址",
    "remote.setup.againDevices": "重新设置：移除这个网址和它的 {n} 台设备",
    "remote.setup.login.hint":
      "在浏览器登录 Cloudflare，并选择你的域名。登录信息会存在你的用户文件夹下的 .cloudflared 文件夹。",
    "remote.setup.login.link": "没有出现浏览器窗口？",
    "remote.setup.login.page": "打开登录页面",
    "remote.setup.login.do": "登录",
    "remote.setup.name.label": "这台电脑的名称（不能和你域名上已有的重复）",
    "remote.setup.name.do": "创建网址",
    "remote.setup.key.hint": "从你的 ngrok 账号复制密钥（authtoken）：",
    "remote.setup.key.label": "密钥",
    "remote.setup.key.name": "付费方案的网址；用免费网址就留空",
    "remote.setup.key.do": "保存",
    "remote.experimental": "实验功能",
    "remote.open": "打开",
    "remote.which": "用哪个网址",
    "remote.elsewhere.hint": "这个设备也能从这里进来，不用再配对。",
    "remote.close": "关闭",
    "remote.state.opening": "正在打开…",
    "remote.state.openingNew": "正在打开…最多要一分钟。",
    "remote.state.open": "已打开，只有配对过的设备能进来。",
    "remote.reason.entrance_stopped": "已关闭：入口停止了，请重新打开。",
    "remote.reason.network_changed": "已关闭：这台电脑的网络地址变了，请重新打开。",
    "remote.reason.no_network": "这台电脑没有连上网络。",
    "remote.reason.program_missing": "需要 Cloudflare 的程序 cloudflared，这台电脑上还没有。",
    "remote.reason.not_supported": "这台电脑没有可用的 cloudflared。",
    "remote.reason.fingerprint_wrong":
      "这个程序和 Cloudflare 公布的不同，已经删除。请不要从其他来源获取。",
    "remote.reason.download_failed": "无法下载程序，请检查网络后再试一次。",
    "remote.reason.setup_needed": "需要先设置一次。",
    "remote.reason.ngrok_missing": "这台电脑没有安装 ngrok，请到 ngrok.com/download 下载。",
    "remote.reason.login_failed": "Cloudflare 的登录没有完成。",
    "remote.reason.name_invalid": "名称格式不对，应该像 kt.example.com。",
    "remote.reason.name_taken": "你的域名已经用了这个名称，请换一个。",
    "remote.reason.wrong_domain":
      "登录的是另一个域名：{detail}。请用那个域名的名称，或删除 .cloudflared 文件夹里的 cert.pem 再重新登录。",
    "remote.reason.setup_failed": "设置失败，原因请看日志。",
    "remote.reason.key_invalid": "这看起来不是 ngrok 的密钥。",
    "remote.reason.key_refused": "ngrok 不接受这个密钥（{detail}），请重新设置。",
    "remote.reason.ngrok_refused":
      "ngrok 拒绝了：{detail}。错误代码的说明见 ngrok.com/docs/errors。",
    "remote.reason.tunnel_failed": "已关闭：隧道没有给网址。请稍后再试，详情请看日志。",
    "remote.reason.failed": "无法打开，原因请看日志。",
    "remote.pair.title": "添加设备",
    "remote.pair.qr": "给设备扫描的二维码",
    "remote.pair.scan": "用手机的相机扫描二维码。",
    "remote.pair.compare": "手机会显示一组数字，在这里核对后允许手机。",
    "remote.pair.type": "或在设备上输入这个配对码（iPhone 或 iPad 主屏幕上的 KT 会要求输入）：",
    "remote.pair.link": "或在设备上打开这个链接：",
    "remote.pair.left": "{time} 内有效，只能用于一台设备。",
    "remote.pair.voided": "输错次数太多，这个配对码已经失效。",
    "remote.pair.another": "每台设备都要单独的配对码。",
    "remote.pair.show": "显示二维码",
    "remote.devices.title": "已配对的设备",
    "remote.device.unknown": "未知的设备",
    "remote.device.connected": "当前已连接",
    "remote.device.used": "上次使用：{time}",
    "remote.device.removeNamed": "移除 {name}",
    "remote.ask.later": "之后仍可到设置的“手机与远程”回答。",
    "remote.ask.waits": "{name} 正在等你回答。",
    "remote.ask.answer": "回答",
    "remote.ask.title": "允许 {name}？",
    "remote.ask.compare": "设备上必须显示相同的数字：",
    "remote.ask.means":
      "允许后，它能做你在这里能做的事，包括使用终端。如果你刚才没有扫描二维码，请拒绝。",
    "remote.ask.allow": "数字相同，允许",
    "remote.ask.refuse": "拒绝",
    "remote.pages.title": "其他 KohakuTerrarium 的网页",
    "remote.pages.hint":
      "KT 没有设置登录，所以在你允许之前，它不会响应互联网上的网页。你自己网络上的网页不受影响。",
    "remote.pages.allow": "允许另一个网页",
    "remote.pages.allowHint": "只对一个浏览器里的一个网站有效。那个网页会要求输入配对码。",
    "remote.pages.show": "显示配对码",
    "remote.pages.compareThere":
      "那个网页会显示一组数字。请在运行 KT 的电脑或配对过的设备上核对，并在那里允许。",
    "remote.pages.qr": "给网页用的二维码",
    "remote.pages.enter": "在另一个网页里把这个 KT 添加为服务器，再输入这个配对码：",
    "remote.pages.left": "{time} 内有效，只能用于一个网页。",
    "remote.pages.address": "另一个网页的网址，用来生成链接和二维码（可不填）",
    "remote.pages.makeLink": "生成链接",
    "remote.pages.link": "或扫描二维码，或在那个浏览器打开这个链接：",
    "remote.pages.linkHere": "或在这台电脑的浏览器打开这个链接；其他设备连不到这个 KT：",
    "remote.pages.refused": "已拒绝：{name}（{n} 个请求）",
    "remote.pages.refusedHint":
      "如果这是你自己的网站，用配对码允许它。如果请求是经由你自己的反向代理进来的，而且代理会检查谁能进来，就可以全部放行。",
    "remote.pages.nameless": "没有网址的网页",
    "remote.ask.comparePage": "那个网页上必须显示相同的数字：",
    "remote.ask.meansPage":
      "允许后，这个网站在那个浏览器里能做你在这里能做的事，包括使用终端。如果你刚才没有在那里输入配对码，请拒绝。",
    "remote.reason.desktop_only": "桌面版只响应它自己的窗口。",
    "remote.reason.not_needed": "不需要配对码：这个 KT 已经设置了登录，或由你自己保护。",
    "remote.reason.page_invalid": "网址格式不对，应该像 https://kt.example.com 这样。",
    "remote.self.title": "这台设备已配对为 {name}",
    "remote.self.leave": "解除配对",
  },
  ja: {
    "settings.section.remote": "スマホとリモート",
    "settings.desc.remote":
      "スマートフォンからこのコンピューターの KT を使ったり、ChatGPT のようなエージェントにこのコンピューターを使わせたりします。",
    "remote.ways.title": "ほかのデバイスからの接続方法",
    "remote.ways.hint":
      "開くまでは閉じています。同時にいくつでも開けます。一度開くと、閉じるまでは KT を再起動しても自動でまた開きます。一時的なアドレスだけは開きません。",
    "remote.cutOff": "このデバイスは切断されました。アドレスがまた開かれるまで使えません。",
    "remote.state.openHere":
      "開いています。このデバイスはここから入っています。閉じると、誰かがまた開くまでこのデバイスは切断されます。",
    "remote.state.waiting": "今は接続できません。KT が自動でもう一度試します。",
    "remote.reason.library_unfit": "{detail}",
    "remote.reason.open_elsewhere": "このコンピューターの別の KT がこのアドレスを開いています。",
    "remote.shared":
      "kt mcp-serve もこのアドレスを開いているため、接続してきた相手がどちらにつながるかは決まりません。そちらを止めるには、次を実行します：{command}",
    "remote.shared.ngrok":
      "kt mcp-serve もこのアドレスを開いていますが、ngrok が接続するのは片方だけです。そちらを止めるには、次を実行します：{command}",
    "remote.reason.tunnel_ended":
      "閉じました：トンネルのプログラムが終了しました。もう一度開いてください。",
    "remote.devices.hint":
      "デバイスは、削除するまでペアリングされたままです。削除したデバイスはすぐに切断され、使うにはもう一度ペアリングが必要です。",
    "remote.device.unused": "90 日間使われていません。手元にない場合は削除してください。",
    "remote.kept":
      "ペアリング済みのデバイスは、ターミナルを含め、ここでできることをすべて行えます。新しいデバイスの許可もできます。",
    "remote.self.hint": "コンピューターでできることはすべてできます。",
    "remote.pair.compareThere":
      "新しいデバイスに番号が表示されます。KT が動いているコンピューターかペアリング済みのデバイスで番号を確かめ、そこで許可してください。",
    "remote.public.title": "自分のトンネルやプロキシ",
    "remote.public.refused": "拒否しました：{name} 経由のリクエスト",
    "remote.public.unnamed": "トンネル",
    "remote.public.refusedHint":
      "KT にログインがないため、アドレスを知っている人は誰でもこのコンピューターでコマンドを実行できます。自分のトンネルやプロキシがすでに確認している場合は、通してもかまいません。",
    "remote.public.letIn": "通しています：{name}",
    "remote.public.letInHint":
      "このアドレスで KT を開いた人は誰でも使え、このコンピューターでコマンドも実行できます。誰が来たかは自分のプロキシで確かめてください。",
    "remote.public.websites":
      "通すと、ブラウザーで開いているサイトも、アドレスを知っていれば入れます。",
    "remote.public.allow": "自分で保護している",
    "remote.public.allowed": "自分のトンネルやプロキシ経由のリクエストを通しています",
    "remote.public.refuse": "また拒否する",
    "remote.way.home": "自宅のネットワーク",
    "remote.way.home.hint":
      "同じネットワークにあるデバイス用です。暗号化されないため、信頼できるネットワークでのみ使ってください。",
    "remote.quickStays":
      "閉じたあとも、ほかのアドレスも使えるデバイスは、削除するまでペアリングされたままです。このアドレスだけのデバイスは、もう一度ペアリングが必要です。",
    "remote.way.cloudflare_quick": "Cloudflare の一時的なアドレス",
    "remote.way.cloudflare_quick.hint":
      "どこからでも、アカウントなしで使えます。アドレスは開くたびに変わります。通信はすべて Cloudflare を通り、Cloudflare はその内容を読めます。使い続けられる保証もありません。",
    "remote.download": "ダウンロード",
    "remote.download.about":
      "KT は Cloudflare のプログラム {name} を {source} からダウンロードします（{size} MB）。Cloudflare の規約が適用されます：cloudflare.com/website-terms",
    "remote.download.progress": "ダウンロード中… {done} / {size} MB",
    "remote.way.cloudflare_fixed": "Cloudflare の自分のドメイン",
    "remote.way.cloudflare_fixed.hint":
      "どこからでも、一度決めたアドレスで使えます。自分のドメインを管理している無料の Cloudflare アカウントが必要です。通信はすべて Cloudflare を通り、Cloudflare はその内容を読めます。",
    "remote.way.ngrok": "ngrok",
    "remote.way.ngrok.hint":
      "どこからでも、無料の ngrok アカウントの固定アドレスで使えます。無料プランは月 20,000 リクエストと 1 GB までで、最初に開くときに注意のページが出ます。通信はすべて ngrok を通り、ngrok はその内容を読めます。",
    "remote.setup.start": "設定",
    "remote.setup.busy": "処理中…",
    "remote.setup.again": "設定し直す：このアドレスを削除",
    "remote.setup.againDevices": "設定し直す：このアドレスとデバイス {n} 台を削除",
    "remote.setup.login.hint":
      "ブラウザーで Cloudflare にログインし、ドメインを選んでください。ログイン情報はユーザーの .cloudflared フォルダーに保存されます。",
    "remote.setup.login.link": "ブラウザーが開かない場合：",
    "remote.setup.login.page": "ログインページを開く",
    "remote.setup.login.do": "ログイン",
    "remote.setup.name.label": "このコンピューターの名前（ドメインでまだ使っていないもの）",
    "remote.setup.name.do": "アドレスを作成",
    "remote.setup.key.hint": "ngrok アカウントからキー（authtoken）をコピーしてください：",
    "remote.setup.key.label": "キー",
    "remote.setup.key.name": "有料プランのアドレス。無料のアドレスを使う場合は空欄",
    "remote.setup.key.do": "保存",
    "remote.experimental": "実験的機能",
    "remote.open": "開く",
    "remote.which": "使うアドレス",
    "remote.elsewhere.hint": "このデバイスは、もう一度ペアリングしなくてもここから入れます。",
    "remote.close": "閉じる",
    "remote.state.opening": "開いています…",
    "remote.state.openingNew": "開いています…最長 1 分ほどかかります。",
    "remote.state.open": "開いています。ペアリング済みのデバイスだけが入れます。",
    "remote.reason.entrance_stopped": "閉じました：入口が停止しました。もう一度開いてください。",
    "remote.reason.network_changed":
      "閉じました：このコンピューターのネットワークアドレスが変わりました。もう一度開いてください。",
    "remote.reason.no_network": "このコンピューターはネットワークに接続されていません。",
    "remote.reason.program_missing":
      "Cloudflare のプログラム cloudflared が必要ですが、このコンピューターにはまだありません。",
    "remote.reason.not_supported": "このコンピューターで使える cloudflared はありません。",
    "remote.reason.fingerprint_wrong":
      "Cloudflare が公開したプログラムと一致しないため、削除しました。ほかの場所から入手しないでください。",
    "remote.reason.download_failed":
      "プログラムをダウンロードできませんでした。接続を確認して、もう一度試してください。",
    "remote.reason.setup_needed": "最初に一度だけ設定が必要です。",
    "remote.reason.ngrok_missing":
      "このコンピューターに ngrok がありません。ngrok.com/download から入手してください。",
    "remote.reason.login_failed": "Cloudflare のログインが完了しませんでした。",
    "remote.reason.name_invalid": "kt.example.com のような名前ではありません。",
    "remote.reason.name_taken":
      "この名前はドメインですでに使われています。別の名前にしてください。",
    "remote.reason.wrong_domain":
      "別のドメインでログインしています：{detail}。そのドメインの名前を使うか、.cloudflared フォルダーの cert.pem を削除してログインし直してください。",
    "remote.reason.setup_failed": "設定できませんでした。理由はログにあります。",
    "remote.reason.key_invalid": "ngrok のキーではないようです。",
    "remote.reason.key_refused":
      "ngrok がキーを受け付けませんでした（{detail}）。設定し直してください。",
    "remote.reason.ngrok_refused":
      "ngrok に拒否されました：{detail}。コードの説明は ngrok.com/docs/errors にあります。",
    "remote.reason.tunnel_failed":
      "閉じました：トンネルからアドレスを取得できませんでした。後でもう一度試してください。詳細はログにあります。",
    "remote.reason.failed": "開けませんでした。理由はログにあります。",
    "remote.pair.title": "デバイスを追加",
    "remote.pair.qr": "デバイスで読み取る QR コード",
    "remote.pair.scan": "スマートフォンのカメラで QR コードを読み取ります。",
    "remote.pair.compare":
      "スマートフォンに番号が表示されます。ここで同じ番号か確かめて許可します。",
    "remote.pair.type":
      "または、デバイスでこのコードを入力します（iPhone や iPad のホーム画面の KT で求められます）：",
    "remote.pair.link": "または、デバイスでこのリンクを開きます：",
    "remote.pair.left": "残り {time}、1 台だけに使えます。",
    "remote.pair.voided": "間違ったコードが何度も試されたため、このコードは無効になりました。",
    "remote.pair.another": "デバイスごとに別のコードが必要です。",
    "remote.pair.show": "コードを表示",
    "remote.devices.title": "ペアリング済みのデバイス",
    "remote.device.unknown": "不明なデバイス",
    "remote.device.connected": "接続中",
    "remote.device.used": "最終使用：{time}",
    "remote.device.removeNamed": "{name} を削除",
    "remote.ask.later": "あとで設定の「スマホとリモート」から答えられます。",
    "remote.ask.waits": "{name} が回答を待っています。",
    "remote.ask.answer": "答える",
    "remote.ask.title": "{name} を許可しますか？",
    "remote.ask.compare": "デバイスに同じ番号が表示されている必要があります：",
    "remote.ask.means":
      "許可すると、ターミナルを含め、ここでできることを行えるようになります。コードを読み取った覚えがなければ拒否してください。",
    "remote.ask.allow": "番号が同じなので許可",
    "remote.ask.refuse": "拒否",
    "remote.pages.title": "ほかの KohakuTerrarium のページ",
    "remote.pages.hint":
      "KT にログインがないため、ここで許可するまでインターネット上のサイトのページには応答しません。自分のネットワーク内のページには影響しません。",
    "remote.pages.allow": "別のページを許可",
    "remote.pages.allowHint":
      "1 つのサイトの 1 つのブラウザーだけに有効です。ページでコードの入力を求められます。",
    "remote.pages.show": "コードを表示",
    "remote.pages.compareThere":
      "ページに番号が表示されます。KT が動いているコンピューターかペアリング済みのデバイスで番号を確かめ、そこで許可してください。",
    "remote.pages.qr": "ページ用の QR コード",
    "remote.pages.enter":
      "別のページでこの KT をサーバーとして追加し、このコードを入力してください：",
    "remote.pages.left": "残り {time}、1 つのページだけに使えます。",
    "remote.pages.address": "別のページのアドレス。リンクと QR コードを作ります（省略可）",
    "remote.pages.makeLink": "リンクを作成",
    "remote.pages.link": "または QR コードを読み取るか、そのブラウザーでこのリンクを開きます：",
    "remote.pages.linkHere":
      "または、このコンピューターのブラウザーでこのリンクを開きます。ほかのデバイスからはこの KT に接続できません：",
    "remote.pages.refused": "拒否しました：{name}（{n} 件のリクエスト）",
    "remote.pages.refusedHint":
      "自分のサイトなら、コードで許可してください。自分のプロキシがここにつながっていて、入る人を確認している場合は、すべて通してもかまいません。",
    "remote.pages.nameless": "アドレスのないページ",
    "remote.ask.comparePage": "ページに同じ番号が表示されている必要があります：",
    "remote.ask.meansPage":
      "許可すると、このサイトはそのブラウザーで、ターミナルを含め、ここでできることを行えるようになります。そこでコードを入力した覚えがなければ拒否してください。",
    "remote.reason.desktop_only": "デスクトップアプリは自分のウィンドウにしか応答しません。",
    "remote.reason.not_needed":
      "コードは不要です。この KT にはログインがあるか、自分で保護しています。",
    "remote.reason.page_invalid": "https://kt.example.com のようなアドレスではありません。",
    "remote.self.title": "このデバイスは {name} としてペアリング済みです",
    "remote.self.leave": "ペアリングを解除",
  },
  ko: {
    "settings.section.remote": "휴대폰과 원격",
    "settings.desc.remote":
      "휴대폰에서 이 컴퓨터의 KT를 쓰거나 ChatGPT 같은 에이전트가 이 컴퓨터를 쓰게 합니다.",
    "remote.ways.title": "다른 기기가 이 컴퓨터에 연결하는 방법",
    "remote.ways.hint":
      "직접 열기 전에는 닫혀 있고, 여러 개를 동시에 열 수 있습니다. 한 번 열면 닫을 때까지 KT를 다시 시작해도 저절로 다시 열립니다. 임시 주소만 다시 열리지 않습니다.",
    "remote.cutOff": "이 기기의 연결이 끊겼습니다. 주소가 다시 열릴 때까지 사용할 수 없습니다.",
    "remote.state.openHere":
      "열려 있으며, 이 기기도 이 주소로 연결되어 있습니다. 닫으면 누군가 다시 열 때까지 이 기기의 연결이 끊깁니다.",
    "remote.state.waiting": "지금은 연결할 수 없습니다. KT가 스스로 다시 시도합니다.",
    "remote.reason.library_unfit": "{detail}",
    "remote.reason.open_elsewhere": "이 컴퓨터의 다른 KT가 이 주소를 열고 있습니다.",
    "remote.shared":
      "kt mcp-serve도 이 주소를 열고 있어 에이전트나 기기가 둘 중 어느 쪽에든 연결될 수 있습니다. 그쪽을 중지하려면 다음을 실행하세요: {command}",
    "remote.shared.ngrok":
      "kt mcp-serve도 이 주소를 열고 있는데, ngrok은 둘 중 하나로만 연결합니다. 그쪽을 중지하려면 다음을 실행하세요: {command}",
    "remote.reason.tunnel_ended": "닫힘: 터널 프로그램이 끝났습니다. 다시 여세요.",
    "remote.devices.hint":
      "기기는 제거할 때까지 페어링된 상태로 남습니다. 제거한 기기는 바로 연결이 끊기며, 다시 쓰려면 새로 페어링해야 합니다.",
    "remote.device.unused": "90일 동안 사용하지 않았습니다. 더 이상 갖고 있지 않다면 제거하세요.",
    "remote.kept":
      "페어링한 기기는 터미널과 새 기기 허용을 포함해 여기서 할 수 있는 모든 일을 할 수 있습니다.",
    "remote.self.hint": "컴퓨터에서 하는 모든 일을 할 수 있습니다.",
    "remote.pair.compareThere":
      "새 기기에 숫자가 나타납니다. KT가 실행되는 컴퓨터나 페어링한 기기에서 비교하고 거기서 허용하세요.",
    "remote.public.title": "직접 만든 터널이나 프록시",
    "remote.public.refused": "거부함: {name}을(를) 거친 요청",
    "remote.public.unnamed": "터널",
    "remote.public.refusedHint":
      "KT에 로그인이 없어 주소를 아는 사람은 누구나 이 컴퓨터에서 명령을 실행할 수 있습니다. 내 터널이나 프록시가 이미 확인하고 있다면 통과시켜도 됩니다.",
    "remote.public.letIn": "허용됨: {name}",
    "remote.public.letInHint":
      "이 주소로 KT를 여는 사람은 누구나 KT를 쓰고 이 컴퓨터에서 명령을 실행할 수 있으므로, 누구인지는 내 프록시가 확인해야 합니다.",
    "remote.public.websites": "그러면 브라우저에 열린 웹사이트도 주소를 알면 들어올 수 있습니다.",
    "remote.public.allow": "내가 직접 보호함",
    "remote.public.allowed": "직접 만든 터널이나 프록시를 거친 요청을 통과시킵니다",
    "remote.public.refuse": "다시 거부",
    "remote.way.home": "집 네트워크",
    "remote.way.home.hint":
      "같은 네트워크에 있는 기기용입니다. 암호화되지 않으므로 신뢰하는 네트워크에서만 사용하세요.",
    "remote.quickStays":
      "닫은 뒤에도 다른 주소도 쓸 수 있는 기기는 삭제할 때까지 페어링된 상태로 남습니다. 이 주소만 쓰는 기기는 다시 페어링해야 합니다.",
    "remote.way.cloudflare_quick": "Cloudflare 임시 주소",
    "remote.way.cloudflare_quick.hint":
      "어디서나 계정 없이 쓸 수 있습니다. 주소는 열 때마다 바뀝니다. 모든 내용이 Cloudflare를 거치며 Cloudflare가 읽을 수 있고, 계속 작동한다는 보장도 없습니다.",
    "remote.download": "다운로드",
    "remote.download.about":
      "KT가 Cloudflare의 프로그램 {name}을(를) {source}에서 다운로드합니다({size} MB). Cloudflare 약관이 적용됩니다: cloudflare.com/website-terms",
    "remote.download.progress": "다운로드 중… {done} / {size} MB",
    "remote.way.cloudflare_fixed": "Cloudflare의 내 도메인",
    "remote.way.cloudflare_fixed.hint":
      "어디서나 한 번 정한 주소로 쓸 수 있습니다. 내 도메인을 관리하는 무료 Cloudflare 계정이 필요합니다. 모든 내용이 Cloudflare를 거치며 Cloudflare가 읽을 수 있습니다.",
    "remote.way.ngrok": "ngrok",
    "remote.way.ngrok.hint":
      "어디서나 무료 ngrok 계정의 고정 주소로 쓸 수 있습니다. 무료 요금제는 한 달에 요청 20,000개와 1 GB이며 처음 열 때 안내 페이지가 나옵니다. 모든 내용이 ngrok을 거치며 ngrok이 읽을 수 있습니다.",
    "remote.setup.start": "설정",
    "remote.setup.busy": "처리 중…",
    "remote.setup.again": "다시 설정: 이 주소를 제거",
    "remote.setup.againDevices": "다시 설정: 이 주소와 페어링한 기기 {n}대를 제거",
    "remote.setup.login.hint":
      "브라우저에서 Cloudflare에 로그인하고 도메인을 선택하세요. 로그인 정보는 사용자의 .cloudflared 폴더에 저장됩니다.",
    "remote.setup.login.link": "브라우저 창이 없나요?",
    "remote.setup.login.page": "로그인 페이지 열기",
    "remote.setup.login.do": "로그인",
    "remote.setup.name.label": "이 컴퓨터의 이름(도메인에서 아직 쓰지 않은 것)",
    "remote.setup.name.do": "주소 만들기",
    "remote.setup.key.hint": "ngrok 계정에서 키(authtoken)를 복사하세요:",
    "remote.setup.key.label": "키",
    "remote.setup.key.name": "유료 요금제의 주소. 무료 주소를 쓰려면 비워 두세요",
    "remote.setup.key.do": "저장",
    "remote.experimental": "실험 기능",
    "remote.open": "열기",
    "remote.which": "사용할 주소",
    "remote.elsewhere.hint": "이 기기는 다시 페어링하지 않고 여기로도 들어올 수 있습니다.",
    "remote.close": "닫기",
    "remote.state.opening": "여는 중…",
    "remote.state.openingNew": "여는 중… 최대 1분쯤 걸립니다.",
    "remote.state.open": "열려 있습니다. 페어링한 기기만 들어올 수 있습니다.",
    "remote.reason.entrance_stopped": "닫힘: 입구가 멈췄습니다. 다시 여세요.",
    "remote.reason.network_changed": "닫힘: 이 컴퓨터의 네트워크 주소가 바뀌었습니다. 다시 여세요.",
    "remote.reason.no_network": "이 컴퓨터가 네트워크에 연결되어 있지 않습니다.",
    "remote.reason.program_missing":
      "Cloudflare의 프로그램 cloudflared가 필요하지만 이 컴퓨터에 아직 없습니다.",
    "remote.reason.not_supported": "이 컴퓨터에서 쓸 수 있는 cloudflared가 없습니다.",
    "remote.reason.fingerprint_wrong":
      "Cloudflare가 공개한 프로그램과 달라서 삭제했습니다. 다른 곳에서 받지 마세요.",
    "remote.reason.download_failed":
      "프로그램을 다운로드할 수 없습니다. 연결을 확인하고 다시 시도하세요.",
    "remote.reason.setup_needed": "처음에 한 번 설정해야 합니다.",
    "remote.reason.ngrok_missing": "이 컴퓨터에 ngrok이 없습니다. ngrok.com/download에서 받으세요.",
    "remote.reason.login_failed": "Cloudflare 로그인을 마치지 않았습니다.",
    "remote.reason.name_invalid": "kt.example.com 같은 이름이 아닙니다.",
    "remote.reason.name_taken": "도메인에서 이미 쓰는 이름입니다. 다른 이름을 고르세요.",
    "remote.reason.wrong_domain":
      "다른 도메인으로 로그인했습니다: {detail}. 그 도메인의 이름을 쓰거나 .cloudflared 폴더의 cert.pem을 삭제하고 다시 로그인하세요.",
    "remote.reason.setup_failed": "설정하지 못했습니다. 이유는 로그에 있습니다.",
    "remote.reason.key_invalid": "ngrok 키가 아닌 것 같습니다.",
    "remote.reason.key_refused": "ngrok이 키를 받아들이지 않았습니다({detail}). 다시 설정하세요.",
    "remote.reason.ngrok_refused":
      "ngrok이 거부했습니다: {detail}. 코드 설명은 ngrok.com/docs/errors에 있습니다.",
    "remote.reason.tunnel_failed":
      "닫힘: 터널이 주소를 주지 않았습니다. 나중에 다시 시도하세요. 자세한 내용은 로그에 있습니다.",
    "remote.reason.failed": "열 수 없습니다. 이유는 로그에 있습니다.",
    "remote.pair.title": "기기 추가",
    "remote.pair.qr": "기기로 스캔할 QR 코드",
    "remote.pair.scan": "휴대폰 카메라로 QR 코드를 스캔하세요.",
    "remote.pair.compare": "휴대폰에 숫자가 나타납니다. 여기서 비교한 뒤 허용하세요.",
    "remote.pair.type":
      "또는 기기에서 이 코드를 입력하세요. iPhone이나 iPad 홈 화면의 KT가 묻습니다:",
    "remote.pair.link": "또는 기기에서 이 링크를 여세요:",
    "remote.pair.left": "{time} 동안 기기 한 대에만 유효합니다.",
    "remote.pair.voided": "잘못된 코드를 너무 여러 번 입력해 이 코드는 더 이상 쓸 수 없습니다.",
    "remote.pair.another": "기기마다 따로 코드가 필요합니다.",
    "remote.pair.show": "코드 표시",
    "remote.devices.title": "페어링한 기기",
    "remote.device.unknown": "알 수 없는 기기",
    "remote.device.connected": "지금 연결됨",
    "remote.device.used": "마지막 사용: {time}",
    "remote.device.removeNamed": "{name} 제거",
    "remote.ask.later": "나중에 설정의 ‘휴대폰과 원격’에서 답할 수 있습니다.",
    "remote.ask.waits": "{name}이(가) 답을 기다리고 있습니다.",
    "remote.ask.answer": "답하기",
    "remote.ask.title": "{name}을(를) 허용할까요?",
    "remote.ask.compare": "기기에 같은 숫자가 표시되어야 합니다:",
    "remote.ask.means":
      "허용하면 터미널을 포함해 여기서 할 수 있는 일을 할 수 있습니다. 방금 코드를 스캔하지 않았다면 거부하세요.",
    "remote.ask.allow": "숫자 일치, 허용",
    "remote.ask.refuse": "거부",
    "remote.pages.title": "다른 KohakuTerrarium의 페이지",
    "remote.pages.hint":
      "KT에 로그인이 없으므로 여기서 허용하기 전에는 인터넷 사이트의 페이지에 응답하지 않습니다. 내 네트워크의 페이지는 영향을 받지 않습니다.",
    "remote.pages.allow": "다른 페이지 허용",
    "remote.pages.allowHint":
      "한 사이트의 한 브라우저에만 적용됩니다. 그 페이지가 코드를 묻습니다.",
    "remote.pages.show": "코드 표시",
    "remote.pages.compareThere":
      "페이지에 숫자가 나타납니다. KT가 실행되는 컴퓨터나 페어링한 기기에서 비교하고 거기서 허용하세요.",
    "remote.pages.qr": "페이지용 QR 코드",
    "remote.pages.enter": "다른 페이지에서 이 KT를 서버로 추가하고 이 코드를 입력하세요:",
    "remote.pages.left": "{time} 동안 페이지 하나에만 유효합니다.",
    "remote.pages.address": "다른 페이지의 주소(선택 사항, 링크와 QR 코드용)",
    "remote.pages.makeLink": "링크 만들기",
    "remote.pages.link": "또는 QR 코드를 스캔하거나 그 브라우저에서 이 링크를 여세요:",
    "remote.pages.linkHere":
      "또는 이 컴퓨터의 브라우저에서 이 링크를 여세요. 다른 기기는 이 KT에 연결할 수 없습니다:",
    "remote.pages.refused": "거부함: {name} (요청 {n}건)",
    "remote.pages.refusedHint":
      "내 사이트라면 코드로 허용하세요. 내 프록시가 여기로 이어지고 들어오는 사람을 확인하고 있다면 모두 통과시켜도 됩니다.",
    "remote.pages.nameless": "주소가 없는 페이지",
    "remote.ask.comparePage": "페이지에 같은 숫자가 표시되어야 합니다:",
    "remote.ask.meansPage":
      "허용하면 이 사이트가 그 브라우저에서 터미널을 포함해 여기서 할 수 있는 일을 할 수 있습니다. 방금 그곳에 코드를 입력하지 않았다면 거부하세요.",
    "remote.reason.desktop_only": "데스크톱 앱은 자기 창에만 응답합니다.",
    "remote.reason.not_needed":
      "코드가 필요 없습니다. 이 KT에는 로그인이 있거나 직접 보호하고 있습니다.",
    "remote.reason.page_invalid": "https://kt.example.com 같은 주소가 아닙니다.",
    "remote.self.title": "이 기기는 {name}(으)로 페어링되어 있습니다",
    "remote.self.leave": "페어링 해제",
  },
  de: {
    "settings.section.remote": "Handy & Fernzugriff",
    "settings.desc.remote":
      "KT auf diesem Computer vom Handy aus nutzen oder einen Agenten wie ChatGPT diesen Computer nutzen lassen.",
    "remote.ways.title": "Wie andere Geräte diesen Computer erreichen",
    "remote.ways.hint":
      "Geschlossen, bis du sie öffnest; mehrere können gleichzeitig offen sein. Was du geöffnet hast, öffnet sich nach jedem Neustart von KT von selbst wieder, bis du es schließt. Nur eine vorübergehende Adresse nicht.",
    "remote.cutOff": "Dieses Gerät ist jetzt getrennt, bis die Adresse wieder geöffnet wird.",
    "remote.state.openHere":
      "Offen, und dieses Gerät ist auf diesem Weg verbunden. Wenn du ihn schließt, ist dieses Gerät getrennt, bis jemand ihn wieder öffnet.",
    "remote.state.waiting": "Gerade nicht erreichbar. KT versucht es von selbst erneut.",
    "remote.reason.library_unfit": "{detail}",
    "remote.reason.open_elsewhere":
      "Ein anderes KT auf diesem Computer hat diese Adresse geöffnet.",
    "remote.shared":
      "kt mcp-serve hat diese Adresse auch offen, ein Agent oder Gerät kann also bei jedem der beiden landen. Das andere beendest du mit: {command}",
    "remote.shared.ngrok":
      "kt mcp-serve hat diese Adresse auch offen, und ngrok führt nur zu einem der beiden. Das andere beendest du mit: {command}",
    "remote.reason.tunnel_ended": "Geschlossen: Das Tunnelprogramm wurde beendet. Öffne es erneut.",
    "remote.devices.hint":
      "Ein Gerät bleibt gekoppelt, bis du es entfernst. Ein entferntes Gerät wird sofort getrennt und muss neu gekoppelt werden.",
    "remote.device.unused": "Seit 90 Tagen nicht genutzt. Entferne es, wenn du es nicht mehr hast.",
    "remote.kept":
      "Ein gekoppeltes Gerät kann alles, was du hier kannst, auch das Terminal nutzen. Es kann auch ein neues Gerät erlauben.",
    "remote.self.hint": "Es kann alles, was du am Computer kannst.",
    "remote.pair.compareThere":
      "Das neue Gerät zeigt eine Zahl. Vergleiche sie an dem Computer, auf dem KT läuft, oder an einem gekoppelten Gerät, und erlaube das Gerät dort.",
    "remote.public.title": "Dein eigener Tunnel oder Proxy",
    "remote.public.refused": "Abgelehnt: eine Anfrage über {name}",
    "remote.public.unnamed": "einen Tunnel",
    "remote.public.refusedHint":
      "KT hat keine Anmeldung, also könnte jeder, der die Adresse kennt, auf diesem Computer Befehle ausführen. Wenn dein eigener Tunnel oder Proxy schon prüft, wer hineinkommt, lass die Anfragen durch.",
    "remote.public.letIn": "Zugelassen: {name}",
    "remote.public.letInHint":
      "Wer KT unter dieser Adresse öffnet, kann es benutzen und auf diesem Computer Befehle ausführen. Dein eigener Proxy muss also prüfen, wer das ist.",
    "remote.public.websites":
      "Dann kommen auch Websites herein, die in einem Browser offen sind und die Adresse kennen.",
    "remote.public.allow": "Ich schütze es selbst",
    "remote.public.allowed": "Anfragen über deinen eigenen Tunnel oder Proxy werden durchgelassen",
    "remote.public.refuse": "Wieder ablehnen",
    "remote.way.home": "Heimnetz",
    "remote.way.home.hint":
      "Für Geräte im selben Netz. Die Verbindung ist nicht verschlüsselt, nutze sie nur in einem Netz, dem du vertraust.",
    "remote.quickStays":
      "Nach dem Schließen bleibt ein Gerät, das hier noch eine andere Adresse hat, gekoppelt, bis du es entfernst. Eines, das nur diese Adresse kennt, muss neu gekoppelt werden.",
    "remote.way.cloudflare_quick": "Vorübergehende Cloudflare-Adresse",
    "remote.way.cloudflare_quick.hint":
      "Von überall, ohne Konto. Die Adresse ist jedes Mal neu. Alles läuft über Cloudflare, das mitlesen kann, und Cloudflare verspricht nicht, dass sie dauerhaft funktioniert.",
    "remote.download": "Herunterladen",
    "remote.download.about":
      "KT lädt {name}, ein Programm von Cloudflare, von {source} herunter ({size} MB). Es gelten die Bedingungen von Cloudflare: cloudflare.com/website-terms",
    "remote.download.progress": "Wird heruntergeladen… {done} von {size} MB",
    "remote.way.cloudflare_fixed": "Eigene Domain bei Cloudflare",
    "remote.way.cloudflare_fixed.hint":
      "Von überall, unter einer Adresse, die du einmal wählst. Braucht ein kostenloses Cloudflare-Konto, das eine Domain von dir verwaltet. Alles läuft über Cloudflare, das mitlesen kann.",
    "remote.way.ngrok": "ngrok",
    "remote.way.ngrok.hint":
      "Von überall, unter der festen Adresse deines kostenlosen ngrok-Kontos. Der kostenlose Tarif hat 20.000 Anfragen und 1 GB im Monat und zeigt beim ersten Besuch einen Hinweis. Alles läuft über ngrok, das mitlesen kann.",
    "remote.setup.start": "Einrichten",
    "remote.setup.busy": "Wird ausgeführt…",
    "remote.setup.again": "Neu einrichten: entfernt diese Adresse",
    "remote.setup.againDevices":
      "Neu einrichten: entfernt diese Adresse und ihre gekoppelten Geräte ({n})",
    "remote.setup.login.hint":
      "Melde dich im Browser bei Cloudflare an und wähle deine Domain. Die Anmeldung wird in deinem persönlichen Ordner unter .cloudflared gespeichert.",
    "remote.setup.login.link": "Kein Browserfenster?",
    "remote.setup.login.page": "Anmeldeseite öffnen",
    "remote.setup.login.do": "Anmelden",
    "remote.setup.name.label": "Name für diesen Computer, der auf deiner Domain noch frei ist",
    "remote.setup.name.do": "Adresse anlegen",
    "remote.setup.key.hint": "Kopiere den Schlüssel (authtoken) aus deinem ngrok-Konto:",
    "remote.setup.key.label": "Schlüssel",
    "remote.setup.key.name": "Adresse eines bezahlten Tarifs; leer lassen für die kostenlose",
    "remote.setup.key.do": "Speichern",
    "remote.experimental": "Experimentell",
    "remote.open": "Öffnen",
    "remote.which": "Über welche Adresse",
    "remote.elsewhere.hint":
      "Dieses Gerät kommt auch hier hinein, ohne erneut gekoppelt zu werden.",
    "remote.close": "Schließen",
    "remote.state.opening": "Wird geöffnet…",
    "remote.state.openingNew": "Wird geöffnet… Das dauert bis zu einer Minute.",
    "remote.state.open": "Offen. Nur gekoppelte Geräte kommen hinein.",
    "remote.reason.entrance_stopped":
      "Geschlossen: Der Eingang wurde beendet. Öffne ihn noch einmal.",
    "remote.reason.network_changed":
      "Geschlossen: Dieser Computer hat jetzt eine andere Netzadresse. Öffne es noch einmal.",
    "remote.reason.no_network": "Dieser Computer ist mit keinem Netz verbunden.",
    "remote.reason.program_missing":
      "Braucht cloudflared, ein Programm von Cloudflare, das auf diesem Computer noch fehlt.",
    "remote.reason.not_supported": "Für diesen Computer gibt es kein cloudflared.",
    "remote.reason.fingerprint_wrong":
      "Das Programm ist nicht das von Cloudflare veröffentlichte und wurde gelöscht. Hole es nicht aus einer anderen Quelle.",
    "remote.reason.download_failed":
      "Das Programm konnte nicht heruntergeladen werden. Prüfe die Verbindung und versuche es erneut.",
    "remote.reason.setup_needed": "Muss einmal eingerichtet werden.",
    "remote.reason.ngrok_missing":
      "ngrok ist auf diesem Computer nicht installiert. Du bekommst es unter ngrok.com/download.",
    "remote.reason.login_failed": "Die Anmeldung bei Cloudflare wurde nicht abgeschlossen.",
    "remote.reason.name_invalid": "Das ist kein Name wie kt.example.com.",
    "remote.reason.name_taken": "Deine Domain verwendet diesen Namen schon. Wähle einen anderen.",
    "remote.reason.wrong_domain":
      "Die Anmeldung gilt für eine andere Domain: {detail}. Nimm einen Namen dieser Domain oder lösche cert.pem im Ordner .cloudflared und melde dich neu an.",
    "remote.reason.setup_failed":
      "Die Einrichtung ist fehlgeschlagen. Der Grund steht im Protokoll.",
    "remote.reason.key_invalid": "Das sieht nicht wie ein ngrok-Schlüssel aus.",
    "remote.reason.key_refused":
      "ngrok hat den Schlüssel nicht angenommen ({detail}). Richte es neu ein.",
    "remote.reason.ngrok_refused":
      "ngrok hat abgelehnt: {detail}. Der Code wird unter ngrok.com/docs/errors erklärt.",
    "remote.reason.tunnel_failed":
      "Geschlossen: Der Tunnel hat keine Adresse geliefert. Versuche es später erneut; mehr steht im Protokoll.",
    "remote.reason.failed": "Konnte nicht geöffnet werden. Der Grund steht im Protokoll.",
    "remote.pair.title": "Gerät hinzufügen",
    "remote.pair.qr": "QR-Code für das Gerät",
    "remote.pair.scan": "Scanne den Code mit der Kamera deines Handys.",
    "remote.pair.compare":
      "Das Handy zeigt eine Zahl. Vergleiche sie hier und erlaube dann das Handy.",
    "remote.pair.type":
      "Oder gib dort diesen Code ein; KT auf dem Startbildschirm eines iPhones oder iPads fragt danach:",
    "remote.pair.link": "Oder öffne diesen Link auf dem Gerät:",
    "remote.pair.left": "Noch {time} gültig, für ein Gerät.",
    "remote.pair.voided":
      "Der Code ist nicht mehr gültig, weil zu oft ein falscher versucht wurde.",
    "remote.pair.another": "Jedes Gerät braucht einen eigenen Code.",
    "remote.pair.show": "Code anzeigen",
    "remote.devices.title": "Gekoppelte Geräte",
    "remote.device.unknown": "Unbekanntes Gerät",
    "remote.device.connected": "Gerade verbunden",
    "remote.device.used": "Zuletzt genutzt: {time}",
    "remote.device.removeNamed": "{name} entfernen",
    "remote.ask.later":
      "Du kannst noch in den Einstellungen unter „Handy & Fernzugriff“ antworten.",
    "remote.ask.waits": "{name} wartet auf deine Antwort.",
    "remote.ask.answer": "Antworten",
    "remote.ask.title": "{name} erlauben?",
    "remote.ask.compare": "Das Gerät muss dieselbe Zahl zeigen:",
    "remote.ask.means":
      "Es kann dann, was du hier kannst, auch das Terminal nutzen. Lehne ab, wenn du nicht gerade einen Code gescannt hast.",
    "remote.ask.allow": "Gleiche Zahl, erlauben",
    "remote.ask.refuse": "Ablehnen",
    "remote.pages.title": "Seiten eines anderen KohakuTerrariums",
    "remote.pages.hint":
      "KT hat keine Anmeldung und antwortet Seiten aus dem Internet deshalb erst, wenn du sie hier erlaubst. Seiten in deinem eigenen Netz betrifft das nicht.",
    "remote.pages.allow": "Weitere Seite erlauben",
    "remote.pages.allowHint": "Für eine Website in einem Browser. Die Seite fragt nach dem Code.",
    "remote.pages.show": "Code anzeigen",
    "remote.pages.compareThere":
      "Die Seite zeigt eine Zahl. Vergleiche sie an dem Computer, auf dem KT läuft, oder an einem gekoppelten Gerät, und erlaube die Seite dort.",
    "remote.pages.qr": "QR-Code für die Seite",
    "remote.pages.enter":
      "Füge dieses KT auf der anderen Seite als Server hinzu und gib diesen Code ein:",
    "remote.pages.left": "Noch {time} gültig, für eine Seite.",
    "remote.pages.address": "Adresse der anderen Seite, für Link und QR-Code (optional)",
    "remote.pages.makeLink": "Link erstellen",
    "remote.pages.link": "Oder scanne den QR-Code oder öffne diesen Link in dem Browser:",
    "remote.pages.linkHere":
      "Oder öffne diesen Link in einem Browser auf diesem Computer; andere Geräte erreichen dieses KT nicht:",
    "remote.pages.refused": ({ name, n }) =>
      `Abgelehnt: ${name} (${n} ${n === 1 ? "Anfrage" : "Anfragen"})`,
    "remote.pages.refusedHint":
      "Ist das deine Website, erlaube sie mit einem Code. Führt dein eigener Proxy hierher und prüft, wer hineinkommt, lass alles durch.",
    "remote.pages.nameless": "eine Seite ohne Adresse",
    "remote.ask.comparePage": "Die Seite muss dieselbe Zahl zeigen:",
    "remote.ask.meansPage":
      "Diese Website kann dann in dem Browser, was du hier kannst, auch das Terminal nutzen. Lehne ab, wenn du den Code nicht gerade dort eingegeben hast.",
    "remote.reason.desktop_only": "Die Desktop-App antwortet nur ihrem eigenen Fenster.",
    "remote.reason.not_needed":
      "Kein Code nötig: Dieses KT hat eine Anmeldung oder du schützt es selbst.",
    "remote.reason.page_invalid": "Das ist keine Adresse wie https://kt.example.com.",
    "remote.self.title": "Dieses Gerät ist gekoppelt als {name}",
    "remote.self.leave": "Kopplung aufheben",
  },
}
