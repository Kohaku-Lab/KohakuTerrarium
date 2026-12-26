/** Using this computer from an agent elsewhere: folders, the address, and who was allowed. */
export default {
  en: {
    "remote.agents.unused": "Has not been here yet",
    "remote.way.openai": "OpenAI's tunnel",
    "remote.agents.way.openai":
      "For ChatGPT only, and without a public address. Needs an OpenAI Platform account and OpenAI's program tunnel-client.",
    "remote.agents.openai.title": "ID of the tunnel",
    "remote.agents.openai.open": "Open. Only ChatGPT gets in, through your tunnel.",
    "remote.agents.openai.only": "Only ChatGPT gets in, through your tunnel.",
    "remote.agents.openai.1":
      "Open chatgpt.com/plugins, press + and choose “Add custom MCP server”.",
    "remote.agents.openai.2":
      "Under “Connection”, choose “Tunnel” and then your tunnel, or paste the ID above.",
    "remote.agents.openai.3":
      "Choose “I understand and want to continue” and “Create as a plugin”, and install the plugin. In a chat, type @ and choose KT.",
    "remote.agents.setupAgain": "Set up again",
    "remote.setup.tunnel.hint":
      "Create a tunnel and a key at OpenAI, then download tunnel-client and unpack it:",
    "remote.setup.tunnel.id": "ID of the tunnel",
    "remote.setup.tunnel.program": "Path to tunnel-client; leave empty if it is on the PATH",
    "remote.setup.tunnel.do": "Save",
    "remote.reason.tunnel_client_missing":
      "tunnel-client is not on this computer. Get it from github.com/openai/tunnel-client.",
    "remote.reason.tunnel_client_silent":
      "tunnel-client did not answer. Start it once in a terminal to see why; macOS may first ask whether it may run.",
    "remote.reason.tunnel_id_invalid": "This is not the ID of a tunnel. It begins with tunnel_.",
    "remote.reason.openai_key_invalid": "This does not look like an OpenAI key.",
    "remote.reason.program_not_found": "There is no such program. Enter the whole path.",
    "remote.reason.openai_refused":
      "OpenAI refused the tunnel ({detail}). Check its ID, the key and the rights of the key.",
    "remote.reason.openai_unreachable": "tunnel-client does not reach OpenAI. The log says why.",
    "remote.part.devices": "Phones and devices",
    "remote.part.agents": "Agents",
    "remote.agents.intro":
      "Let an agent such as ChatGPT work in folders on this computer: read and change files, run commands.",
    "remote.agents.ask.compare": "The page of the agent must show the same number:",
    "remote.agents.ask.here": "It asks from a program on the computer where that page is open.",
    "remote.agents.ask.host": "It says that it goes back to {host}. Only the number proves it.",
    "remote.agents.ask.means":
      "It can then change files and run commands on this computer. Refuse if you did not just add an agent.",
    "remote.agents.ask.there": "Answer at the computer KT runs on, or on a paired device.",
    "remote.agents.address.title": "Address for agents",
    "remote.agents.open": "Open. An agent gets in only after you allowed it.",
    "remote.agents.checking": "Checking that nobody gets in without your permission…",
    "remote.agents.quickEnds":
      "This address ends when KT or the connection ends. Then remove KT in ChatGPT or Claude, add it again with the new address, and allow it here once more.",
    "remote.agents.ways.title": "How agents reach this computer",
    "remote.agents.ways.hint":
      "A fixed address opens again by itself when KT restarts, and the agents keep working.",
    "remote.agents.way.cloudflare_quick":
      "No account needed, good for trying it out. The address is new each time, so you have to add KT again in ChatGPT or Claude after every restart.",
    "remote.agents.way.cloudflare_fixed":
      "The address stays the same. Needs a free Cloudflare account that manages a domain of yours.",
    "remote.agents.way.ngrok":
      "The address stays the same. Needs a free ngrok account; 20,000 requests a month.",
    "remote.agents.folderFirst": "Choose a folder first.",
    "remote.agents.wayFirst": "Choose how agents reach this computer.",
    "remote.agents.setupFirst": "Finish the setup above first.",
    "remote.agents.onlyAllowed": "Nobody gets in until you allow them.",
    "remote.agents.folders.title": "Folders",
    "remote.agents.folders.hint":
      "Where agents work. Commands they run can also reach the rest of this computer. kt mcp-serve uses the same list.",
    "remote.agents.folders.gone": "This folder is not there any more.",
    "remote.agents.folders.other": "Another folder…",
    "remote.agents.add.title": "Add an agent",
    "remote.agents.add.more": "One more agent",
    "remote.agents.add.moreHint": "ChatGPT, Claude, Claude Code and others that speak MCP.",
    "remote.agents.add.do": "Show the steps",
    "remote.agents.add.waits":
      "Waiting for the agent. For {time} its question opens here by itself; later it is in the list on this page.",
    "remote.agents.client.other": "Others",
    "remote.agents.other.signs": "One that can sign in: give it the address above. For example:",
    "remote.agents.other.key":
      "One that cannot sign in: make an address of its own, with a key in it.",
    "remote.agents.key.name": "Name of the agent",
    "remote.agents.key.make": "Make an address",
    "remote.agents.key.keep": "Whoever has this address gets in. Give it to this one agent only.",
    "remote.agents.key.show": "Show its address",
    "remote.agents.list": "Allowed agents",
    "remote.agents.more": "Details",
    "remote.agents.less": "Less",
    "remote.agents.nothing": "It has not done anything since KT started.",
    "remote.agents.screen": "Use a screen",
    "remote.agents.screen.hint":
      "It sees a screen and uses mouse and keyboard, in the places chosen under “Computer and browser”.",
    "remote.agents.screen.none": "First choose a place under “Computer and browser” in Settings.",
    "remote.agents.manage": "Manage KT",
    "remote.agents.manage.hint":
      "It sees every session, starts and stops creatures, writes to them and answers their questions.",
    "remote.agents.refresh":
      "After a change here, refresh the tools of KT in ChatGPT or Claude, otherwise it does not see it.",
    "remote.agents.chatgpt.plans":
      "Works on ChatGPT Business, Enterprise and Edu. On other plans, press + and look: if “Add custom MCP server” is missing, your account cannot do it yet, and no setting turns it on.",
    "remote.agents.chatgpt.1":
      "Open chatgpt.com/plugins, press + and choose “Add custom MCP server”.",
    "remote.agents.chatgpt.2":
      "Type a name, such as KT, and paste the address above under “Server URL”.",
    "remote.agents.chatgpt.3":
      "Choose OAuth, then “I understand and want to continue” and “Create as a plugin”.",
    "remote.agents.chatgpt.4": "Install the plugin. A page with a number opens; allow it here.",
    "remote.agents.chatgpt.5": "In a chat, type @ and choose KT.",
    "remote.agents.claude.1":
      "Open claude.ai/customize/connectors, press “Add” and choose “Add custom connector”.",
    "remote.agents.claude.2": "Paste the address above, press “Continue”, then “Add”.",
    "remote.agents.claude.3": "Press “Connect”. A page with a number opens; allow it here.",
  },
  "zh-TW": {
    "remote.agents.unused": "還沒有連線過",
    "remote.way.openai": "OpenAI 的 tunnel",
    "remote.agents.way.openai":
      "只給 ChatGPT 用，沒有公開網址。需要 OpenAI 平台帳號，和 OpenAI 的程式 tunnel-client。",
    "remote.agents.openai.title": "tunnel ID",
    "remote.agents.openai.open": "已開啟。只有 ChatGPT 能從你的 tunnel 進來。",
    "remote.agents.openai.only": "只有 ChatGPT 能從你的 tunnel 進來。",
    "remote.agents.openai.1": "打開 chatgpt.com/plugins，按 +，選「Add custom MCP server」。",
    "remote.agents.openai.2": "在「Connection」選「Tunnel」，再選你的 tunnel，或貼上上面的 ID。",
    "remote.agents.openai.3":
      "按「I understand and want to continue」和「Create as a plugin」，再安裝這個外掛。之後在對話裡輸入 @，選 KT。",
    "remote.agents.setupAgain": "重新設定",
    "remote.setup.tunnel.hint":
      "在 OpenAI 建立一條 tunnel 和一把金鑰，再下載 tunnel-client 解壓縮：",
    "remote.setup.tunnel.id": "tunnel ID",
    "remote.setup.tunnel.program": "tunnel-client 的位置；已在 PATH 裡就留空",
    "remote.setup.tunnel.do": "儲存",
    "remote.reason.tunnel_client_missing":
      "這台電腦沒有 tunnel-client，請到 github.com/openai/tunnel-client 下載。",
    "remote.reason.tunnel_client_silent":
      "tunnel-client 沒有回應。請在終端機執行一次看看原因；macOS 可能要你先允許它執行。",
    "remote.reason.tunnel_id_invalid": "這不是 tunnel ID，tunnel ID 以 tunnel_ 開頭。",
    "remote.reason.openai_key_invalid": "這看起來不是 OpenAI 的金鑰。",
    "remote.reason.program_not_found": "找不到這個程式，請填完整路徑。",
    "remote.reason.openai_refused":
      "OpenAI 拒絕了這條 tunnel（{detail}）。請檢查 tunnel ID、金鑰和金鑰的權限。",
    "remote.reason.openai_unreachable": "tunnel-client 連不到 OpenAI，原因看 log。",
    "remote.part.devices": "手機和裝置",
    "remote.part.agents": "agent",
    "remote.agents.intro": "讓 ChatGPT 這類 agent 在這台電腦的資料夾裡工作：讀寫檔案、執行指令。",
    "remote.agents.ask.compare": "agent 打開的頁面上必須顯示相同的數字：",
    "remote.agents.ask.here": "請求來自打開那個頁面的電腦上的程式。",
    "remote.agents.ask.host": "它自稱允許後會回到 {host}，但只有核對數字才能證明。",
    "remote.agents.ask.means":
      "允許後，它可以在這台電腦上修改檔案、執行指令。如果你剛才沒有加入 agent，請拒絕。",
    "remote.agents.ask.there": "請到執行 KT 的電腦或配對過的裝置上回答。",
    "remote.agents.address.title": "給 agent 的網址",
    "remote.agents.open": "已開啟。agent 要你允許過才進得來。",
    "remote.agents.checking": "正在確認未經你允許的人進不來…",
    "remote.agents.quickEnds":
      "KT 結束或連線中斷後，這個網址就失效。那時要在 ChatGPT 或 Claude 裡移除 KT、用新網址重新加入，再回來允許一次。",
    "remote.agents.ways.title": "agent 如何連到這台電腦",
    "remote.agents.ways.hint": "固定的網址在 KT 重新啟動後會自動再開啟，agent 可以直接繼續用。",
    "remote.agents.way.cloudflare_quick":
      "不用帳號，適合試用。網址每次都不同，所以每次重新啟動後，都要在 ChatGPT 或 Claude 裡重新加入 KT。",
    "remote.agents.way.cloudflare_fixed":
      "網址固定。需要免費的 Cloudflare 帳號，和一個由它管理的網域。",
    "remote.agents.way.ngrok": "網址固定。需要免費的 ngrok 帳號，每月 20,000 個請求。",
    "remote.agents.folderFirst": "先選一個資料夾。",
    "remote.agents.wayFirst": "選一種連到這台電腦的方式。",
    "remote.agents.setupFirst": "先完成上面的設定。",
    "remote.agents.onlyAllowed": "沒有你的允許，誰都進不來。",
    "remote.agents.folders.title": "資料夾",
    "remote.agents.folders.hint":
      "agent 在這些資料夾裡工作。它們執行的指令也碰得到電腦的其他地方。kt mcp-serve 用的是同一份清單。",
    "remote.agents.folders.gone": "這個資料夾已經不在了。",
    "remote.agents.folders.other": "其他資料夾…",
    "remote.agents.add.title": "加入 agent",
    "remote.agents.add.more": "再加入一個",
    "remote.agents.add.moreHint": "ChatGPT、Claude、Claude Code，和其他支援 MCP 的 agent。",
    "remote.agents.add.do": "顯示步驟",
    "remote.agents.add.waits":
      "正在等 agent 進來。{time} 內它的請求會自動跳出來，之後則列在這個頁面上。",
    "remote.agents.client.other": "其他",
    "remote.agents.other.signs": "會登入的 agent：給它上面的網址就好。例如：",
    "remote.agents.other.key": "不會登入的 agent：給它一個專用、含金鑰的網址。",
    "remote.agents.key.name": "agent 的名稱",
    "remote.agents.key.make": "產生網址",
    "remote.agents.key.keep": "拿到這個網址的人就進得來，只給這一個 agent。",
    "remote.agents.key.show": "顯示它的網址",
    "remote.agents.list": "已允許的 agent",
    "remote.agents.more": "詳情",
    "remote.agents.less": "收起",
    "remote.agents.nothing": "KT 啟動後，它還沒有做過任何事。",
    "remote.agents.screen": "使用螢幕",
    "remote.agents.screen.hint":
      "能看到螢幕、使用滑鼠和鍵盤，範圍是設定的「電腦和瀏覽器」裡選的地方。",
    "remote.agents.screen.none": "要先到設定的「電腦和瀏覽器」選一個地方。",
    "remote.agents.manage": "管理 KT",
    "remote.agents.manage.hint": "看得到所有對話，能啟動和停止生物、傳訊息給它們、回答它們的問題。",
    "remote.agents.refresh": "改了之後，要在 ChatGPT 或 Claude 裡重新整理 KT 的工具，它才看得到。",
    "remote.agents.chatgpt.plans":
      "ChatGPT 商務、企業和教育方案確定能用。其他方案按 + 看看：沒有「Add custom MCP server」，就是你的帳號還不能用，不用到設定裡找。",
    "remote.agents.chatgpt.1": "打開 chatgpt.com/plugins，按 +，選「Add custom MCP server」。",
    "remote.agents.chatgpt.2": "填一個名稱，例如 KT，把上面的網址貼到「Server URL」。",
    "remote.agents.chatgpt.3":
      "選 OAuth，再按「I understand and want to continue」和「Create as a plugin」。",
    "remote.agents.chatgpt.4": "安裝這個外掛。會打開一個有數字的頁面，回到這裡按允許。",
    "remote.agents.chatgpt.5": "在對話裡輸入 @，選 KT。",
    "remote.agents.claude.1":
      "打開 claude.ai/customize/connectors，按「Add」，選「Add custom connector」。",
    "remote.agents.claude.2": "貼上上面的網址，按「Continue」，再按「Add」。",
    "remote.agents.claude.3": "按「Connect」。會打開一個有數字的頁面，回到這裡按允許。",
  },
  "zh-CN": {
    "remote.agents.unused": "还没有连接过",
    "remote.way.openai": "OpenAI 的隧道",
    "remote.agents.way.openai":
      "只给 ChatGPT 用，没有公开网址。需要 OpenAI 平台账号，和 OpenAI 的程序 tunnel-client。",
    "remote.agents.openai.title": "隧道 ID",
    "remote.agents.openai.open": "已打开。只有 ChatGPT 能从你的隧道进来。",
    "remote.agents.openai.only": "只有 ChatGPT 能从你的隧道进来。",
    "remote.agents.openai.1": "打开 chatgpt.com/plugins，按 +，选“Add custom MCP server”。",
    "remote.agents.openai.2": "在“Connection”选“Tunnel”，再选你的隧道，或粘贴上面的 ID。",
    "remote.agents.openai.3":
      "按“I understand and want to continue”和“Create as a plugin”，再安装这个插件。之后在聊天里输入 @，选 KT。",
    "remote.agents.setupAgain": "重新设置",
    "remote.setup.tunnel.hint": "在 OpenAI 创建一条隧道和一个密钥，再下载 tunnel-client 并解压：",
    "remote.setup.tunnel.id": "隧道 ID",
    "remote.setup.tunnel.program": "tunnel-client 的位置；已在 PATH 里就留空",
    "remote.setup.tunnel.do": "保存",
    "remote.reason.tunnel_client_missing":
      "这台电脑没有 tunnel-client，请到 github.com/openai/tunnel-client 下载。",
    "remote.reason.tunnel_client_silent":
      "tunnel-client 没有响应。请在终端里运行一次看看原因；macOS 可能要你先允许它运行。",
    "remote.reason.tunnel_id_invalid": "这不是隧道 ID，隧道 ID 以 tunnel_ 开头。",
    "remote.reason.openai_key_invalid": "这看起来不是 OpenAI 的密钥。",
    "remote.reason.program_not_found": "找不到这个程序，请填完整路径。",
    "remote.reason.openai_refused":
      "OpenAI 拒绝了这条隧道（{detail}）。请检查隧道 ID、密钥，和密钥的权限。",
    "remote.reason.openai_unreachable": "tunnel-client 连不到 OpenAI，原因请看日志。",
    "remote.part.devices": "手机和设备",
    "remote.part.agents": "Agent",
    "remote.agents.intro": "让 ChatGPT 这类 Agent 在这台电脑的文件夹里工作：读写文件、执行命令。",
    "remote.agents.ask.compare": "Agent 打开的页面上必须显示相同的数字：",
    "remote.agents.ask.here": "请求来自打开那个页面的电脑上的程序。",
    "remote.agents.ask.host": "它自称允许后会回到 {host}，但只有核对数字才能证明。",
    "remote.agents.ask.means":
      "允许后，它可以在这台电脑上修改文件、执行命令。如果你刚才没有添加 Agent，请拒绝。",
    "remote.agents.ask.there": "请到运行 KT 的电脑或配对过的设备上回答。",
    "remote.agents.address.title": "给 Agent 的网址",
    "remote.agents.open": "已打开。Agent 要你允许过才进得来。",
    "remote.agents.checking": "正在确认未经你允许的人进不来…",
    "remote.agents.quickEnds":
      "KT 退出或连接中断后，这个网址就失效。那时要在 ChatGPT 或 Claude 里移除 KT、用新网址重新添加，再回来允许一次。",
    "remote.agents.ways.title": "Agent 如何连到这台电脑",
    "remote.agents.ways.hint": "固定的网址在 KT 重新启动后会自动再打开，Agent 可以直接继续用。",
    "remote.agents.way.cloudflare_quick":
      "不用账号，适合试用。网址每次都不同，所以每次重新启动后，都要在 ChatGPT 或 Claude 里重新添加 KT。",
    "remote.agents.way.cloudflare_fixed":
      "网址固定。需要免费的 Cloudflare 账号，和一个由它管理的域名。",
    "remote.agents.way.ngrok": "网址固定。需要免费的 ngrok 账号，每月 20,000 个请求。",
    "remote.agents.folderFirst": "先选一个文件夹。",
    "remote.agents.wayFirst": "选一种连到这台电脑的方式。",
    "remote.agents.setupFirst": "先完成上面的设置。",
    "remote.agents.onlyAllowed": "没有你的允许，谁都进不来。",
    "remote.agents.folders.title": "文件夹",
    "remote.agents.folders.hint":
      "Agent 在这些文件夹里工作。它们执行的命令也碰得到电脑的其他地方。kt mcp-serve 用的是同一份列表。",
    "remote.agents.folders.gone": "这个文件夹已经不在了。",
    "remote.agents.folders.other": "其他文件夹…",
    "remote.agents.add.title": "添加 Agent",
    "remote.agents.add.more": "再添加一个",
    "remote.agents.add.moreHint": "ChatGPT、Claude、Claude Code，和其他支持 MCP 的 Agent。",
    "remote.agents.add.do": "显示步骤",
    "remote.agents.add.waits":
      "正在等 Agent 进来。{time} 内它的请求会自动跳出来，之后则列在这个页面上。",
    "remote.agents.client.other": "其他",
    "remote.agents.other.signs": "会登录的 Agent：给它上面的网址就好。例如：",
    "remote.agents.other.key": "不会登录的 Agent：给它一个带密钥的专用网址。",
    "remote.agents.key.name": "Agent 的名称",
    "remote.agents.key.make": "生成网址",
    "remote.agents.key.keep": "拿到这个网址的人就进得来，只给这一个 Agent。",
    "remote.agents.key.show": "显示它的网址",
    "remote.agents.list": "已允许的 Agent",
    "remote.agents.more": "详情",
    "remote.agents.less": "收起",
    "remote.agents.nothing": "KT 启动后，它还没有做过任何事。",
    "remote.agents.screen": "使用屏幕",
    "remote.agents.screen.hint":
      "能看到屏幕、使用鼠标和键盘，范围是设置的“电脑和浏览器”里选的地方。",
    "remote.agents.screen.none": "要先到设置的“电脑和浏览器”选一个地方。",
    "remote.agents.manage": "管理 KT",
    "remote.agents.manage.hint": "看得到所有对话，能启动和停止生物、给它们发消息、回答它们的问题。",
    "remote.agents.refresh": "改了之后，要在 ChatGPT 或 Claude 里刷新 KT 的工具，它才看得到。",
    "remote.agents.chatgpt.plans":
      "ChatGPT 商务版、企业版和教育版可以用。其他版本请按 + 看看：没有“Add custom MCP server”，就是你的账号还不能用，设置里也开不出来。",
    "remote.agents.chatgpt.1": "打开 chatgpt.com/plugins，按 +，选“Add custom MCP server”。",
    "remote.agents.chatgpt.2": "填一个名称，例如 KT，把上面的网址贴到“Server URL”。",
    "remote.agents.chatgpt.3":
      "选 OAuth，再按“I understand and want to continue”和“Create as a plugin”。",
    "remote.agents.chatgpt.4": "安装这个插件。会打开一个有数字的页面，回到这里按允许。",
    "remote.agents.chatgpt.5": "在聊天里输入 @，选 KT。",
    "remote.agents.claude.1":
      "打开 claude.ai/customize/connectors，按“Add”，选“Add custom connector”。",
    "remote.agents.claude.2": "粘贴上面的网址，按“Continue”，再按“Add”。",
    "remote.agents.claude.3": "按“Connect”。会打开一个有数字的页面，回到这里按允许。",
  },
  ja: {
    "remote.agents.unused": "まだ使われていません",
    "remote.way.openai": "OpenAI のトンネル",
    "remote.agents.way.openai":
      "ChatGPT 専用で、公開アドレスはありません。OpenAI Platform のアカウントと、OpenAI のプログラム tunnel-client が必要です。",
    "remote.agents.openai.title": "トンネルの ID",
    "remote.agents.openai.open": "開いています。あなたのトンネルから ChatGPT だけが入れます。",
    "remote.agents.openai.only": "あなたのトンネルから ChatGPT だけが入れます。",
    "remote.agents.openai.1":
      "chatgpt.com/plugins を開き、+ を押して「Add custom MCP server」を選びます。",
    "remote.agents.openai.2":
      "「Connection」で「Tunnel」を選び、自分のトンネルを選ぶか、上の ID を貼り付けます。",
    "remote.agents.openai.3":
      "「I understand and want to continue」、「Create as a plugin」の順に押し、プラグインをインストールします。チャットで @ と入力し、KT を選びます。",
    "remote.agents.setupAgain": "設定し直す",
    "remote.setup.tunnel.hint":
      "OpenAI でトンネルとキーを作り、tunnel-client をダウンロードして展開します：",
    "remote.setup.tunnel.id": "トンネルの ID",
    "remote.setup.tunnel.program": "tunnel-client の場所（PATH にあれば空のまま）",
    "remote.setup.tunnel.do": "保存",
    "remote.reason.tunnel_client_missing":
      "このコンピューターに tunnel-client がありません。github.com/openai/tunnel-client から入手してください。",
    "remote.reason.tunnel_client_silent":
      "tunnel-client が応答しませんでした。ターミナルで一度起動して理由を確かめてください。macOS では、先に実行の許可が必要なことがあります。",
    "remote.reason.tunnel_id_invalid": "トンネルの ID ではありません。tunnel_ で始まります。",
    "remote.reason.openai_key_invalid": "OpenAI のキーではないようです。",
    "remote.reason.program_not_found": "そのプログラムはありません。完全なパスを入力してください。",
    "remote.reason.openai_refused":
      "OpenAI がトンネルを拒否しました（{detail}）。ID、キー、キーの権限を確認してください。",
    "remote.reason.openai_unreachable":
      "tunnel-client が OpenAI に接続できません。理由はログにあります。",
    "remote.part.devices": "スマホとデバイス",
    "remote.part.agents": "エージェント",
    "remote.agents.intro":
      "ChatGPT のようなエージェントに、このコンピューターのフォルダーで作業させます。ファイルの読み書きとコマンドの実行ができます。",
    "remote.agents.ask.compare": "エージェントのページに同じ番号が表示されている必要があります：",
    "remote.agents.ask.here": "そのページを開いているコンピューター上のプログラムからの要求です。",
    "remote.agents.ask.host":
      "戻り先は {host} だと名乗っています。本物かどうかは番号でしか確かめられません。",
    "remote.agents.ask.means":
      "許可すると、このコンピューターでファイルの変更とコマンドの実行ができます。いまエージェントを追加していないなら拒否してください。",
    "remote.agents.ask.there":
      "KT が動いているコンピューターかペアリング済みのデバイスで答えてください。",
    "remote.agents.address.title": "エージェント用のアドレス",
    "remote.agents.open": "開いています。許可したエージェントだけが入れます。",
    "remote.agents.checking": "許可なしでは入れないことを確認しています…",
    "remote.agents.quickEnds":
      "KT か接続が終わると、このアドレスは使えなくなります。そのときは ChatGPT や Claude で KT を削除し、新しいアドレスで追加し直して、ここでもう一度許可します。",
    "remote.agents.ways.title": "エージェントからの接続方法",
    "remote.agents.ways.hint":
      "固定のアドレスは KT を再起動すると自動でまた開き、エージェントはそのまま使えます。",
    "remote.agents.way.cloudflare_quick":
      "アカウントは不要で、試すのに向いています。アドレスは毎回変わるので、再起動のたびに ChatGPT や Claude で KT を追加し直します。",
    "remote.agents.way.cloudflare_fixed":
      "アドレスは変わりません。自分のドメインを管理している無料の Cloudflare アカウントが必要です。",
    "remote.agents.way.ngrok":
      "アドレスは変わりません。無料の ngrok アカウントが必要で、月 20,000 リクエストまでです。",
    "remote.agents.folderFirst": "先にフォルダーを選んでください。",
    "remote.agents.wayFirst": "接続方法を選んでください。",
    "remote.agents.setupFirst": "先に上の設定を済ませてください。",
    "remote.agents.onlyAllowed": "許可するまで、誰も入れません。",
    "remote.agents.folders.title": "フォルダー",
    "remote.agents.folders.hint":
      "エージェントが作業する場所です。実行するコマンドは、コンピューターのほかの場所にも届きます。kt mcp-serve も同じ一覧を使います。",
    "remote.agents.folders.gone": "このフォルダーはもうありません。",
    "remote.agents.folders.other": "ほかのフォルダー…",
    "remote.agents.add.title": "エージェントを追加",
    "remote.agents.add.more": "もう 1 つ追加",
    "remote.agents.add.moreHint": "ChatGPT、Claude、Claude Code など、MCP に対応したもの。",
    "remote.agents.add.do": "手順を表示",
    "remote.agents.add.waits":
      "エージェントを待っています。あと {time} は許可の確認が自動で開き、そのあとはこのページの一覧に表示されます。",
    "remote.agents.client.other": "その他",
    "remote.agents.other.signs": "ログインできるエージェントには、上のアドレスを渡します。例：",
    "remote.agents.other.key":
      "ログインできないエージェントには、キー入りの専用アドレスを作ります。",
    "remote.agents.key.name": "エージェントの名前",
    "remote.agents.key.make": "アドレスを作る",
    "remote.agents.key.keep":
      "このアドレスを知っている人は誰でも入れます。このエージェントだけに渡してください。",
    "remote.agents.key.show": "アドレスを表示",
    "remote.agents.list": "許可したエージェント",
    "remote.agents.more": "詳細",
    "remote.agents.less": "閉じる",
    "remote.agents.nothing": "KT の起動後、まだ何もしていません。",
    "remote.agents.screen": "画面を使う",
    "remote.agents.screen.hint":
      "画面を見て、マウスとキーボードを使います。場所は「コンピューターとブラウザー」で選んだものです。",
    "remote.agents.screen.none": "先に設定の「コンピューターとブラウザー」で場所を選んでください。",
    "remote.agents.manage": "KT を管理する",
    "remote.agents.manage.hint":
      "すべてのセッションを見て、クリーチャーを起動・停止し、メッセージを送り、質問に答えます。",
    "remote.agents.refresh":
      "変更したら、ChatGPT や Claude で KT のツールを更新してください。更新するまで反映されません。",
    "remote.agents.chatgpt.plans":
      "ChatGPT の Business、Enterprise、Edu プランでは確実に使えます。ほかのプランでは + を押して確かめてください。「Add custom MCP server」がなければ、そのアカウントではまだ使えません。設定を探す必要はありません。",
    "remote.agents.chatgpt.1":
      "chatgpt.com/plugins を開き、+ を押して「Add custom MCP server」を選びます。",
    "remote.agents.chatgpt.2":
      "名前（KT など）を入力し、上のアドレスを「Server URL」に貼り付けます。",
    "remote.agents.chatgpt.3":
      "OAuth を選び、「I understand and want to continue」、「Create as a plugin」の順に押します。",
    "remote.agents.chatgpt.4":
      "プラグインをインストールします。番号の出たページが開いたら、ここで許可します。",
    "remote.agents.chatgpt.5": "チャットで @ と入力し、KT を選びます。",
    "remote.agents.claude.1":
      "claude.ai/customize/connectors を開き、「Add」を押して「Add custom connector」を選びます。",
    "remote.agents.claude.2": "上のアドレスを貼り付け、「Continue」、「Add」の順に押します。",
    "remote.agents.claude.3":
      "「Connect」を押します。番号の出たページが開いたら、ここで許可します。",
  },
  ko: {
    "remote.agents.unused": "아직 사용한 적 없음",
    "remote.way.openai": "OpenAI 터널",
    "remote.agents.way.openai":
      "ChatGPT 전용이며 공개 주소가 없습니다. OpenAI Platform 계정과 OpenAI 프로그램 tunnel-client가 필요합니다.",
    "remote.agents.openai.title": "터널 ID",
    "remote.agents.openai.open": "열려 있습니다. 내 터널로 ChatGPT만 들어올 수 있습니다.",
    "remote.agents.openai.only": "내 터널로 ChatGPT만 들어올 수 있습니다.",
    "remote.agents.openai.1":
      "chatgpt.com/plugins 를 열고 +를 눌러 ‘Add custom MCP server’를 고르세요.",
    "remote.agents.openai.2":
      "‘Connection’에서 ‘Tunnel’을 고른 다음, 내 터널을 고르거나 위 ID를 붙여 넣으세요.",
    "remote.agents.openai.3":
      "‘I understand and want to continue’, ‘Create as a plugin’을 차례로 누르고 플러그인을 설치하세요. 대화에서 @를 입력하고 KT를 고르세요.",
    "remote.agents.setupAgain": "다시 설정",
    "remote.setup.tunnel.hint":
      "OpenAI에서 터널과 키를 만든 다음 tunnel-client를 내려받아 압축을 푸세요:",
    "remote.setup.tunnel.id": "터널 ID",
    "remote.setup.tunnel.program": "tunnel-client 위치 (PATH에 있으면 비워 두기)",
    "remote.setup.tunnel.do": "저장",
    "remote.reason.tunnel_client_missing":
      "이 컴퓨터에 tunnel-client가 없습니다. github.com/openai/tunnel-client 에서 받으세요.",
    "remote.reason.tunnel_client_silent":
      "tunnel-client가 응답하지 않았습니다. 터미널에서 한 번 실행해 이유를 확인하세요. macOS에서는 먼저 실행을 허용해야 할 수 있습니다.",
    "remote.reason.tunnel_id_invalid": "터널 ID가 아닙니다. tunnel_ 로 시작합니다.",
    "remote.reason.openai_key_invalid": "OpenAI 키가 아닌 것 같습니다.",
    "remote.reason.program_not_found": "그런 프로그램이 없습니다. 전체 경로를 입력하세요.",
    "remote.reason.openai_refused":
      "OpenAI가 터널을 거부했습니다({detail}). ID와 키, 키의 권한을 확인하세요.",
    "remote.reason.openai_unreachable":
      "tunnel-client가 OpenAI에 연결하지 못합니다. 이유는 로그에 있습니다.",
    "remote.part.devices": "휴대폰과 기기",
    "remote.part.agents": "에이전트",
    "remote.agents.intro":
      "ChatGPT 같은 에이전트가 이 컴퓨터의 폴더에서 일하게 합니다. 파일을 읽고 고치고 명령을 실행합니다.",
    "remote.agents.ask.compare": "에이전트가 연 페이지에 같은 숫자가 보여야 합니다:",
    "remote.agents.ask.here": "그 페이지가 열려 있는 컴퓨터의 프로그램이 요청했습니다.",
    "remote.agents.ask.host":
      "허용하면 {host}(으)로 돌아간다고 합니다. 확실한 증거는 숫자뿐입니다.",
    "remote.agents.ask.means":
      "허용하면 이 컴퓨터에서 파일을 고치고 명령을 실행할 수 있습니다. 방금 에이전트를 추가하지 않았다면 거부하세요.",
    "remote.agents.ask.there": "KT가 실행 중인 컴퓨터나 페어링한 기기에서 답하세요.",
    "remote.agents.address.title": "에이전트용 주소",
    "remote.agents.open": "열려 있습니다. 허용한 에이전트만 들어올 수 있습니다.",
    "remote.agents.checking": "허용 없이는 들어올 수 없는지 확인하는 중…",
    "remote.agents.quickEnds":
      "KT나 연결이 끝나면 이 주소는 더 이상 쓸 수 없습니다. 그때는 ChatGPT나 Claude에서 KT를 제거하고 새 주소로 다시 추가한 뒤 여기서 한 번 더 허용하세요.",
    "remote.agents.ways.title": "에이전트가 이 컴퓨터에 연결하는 방법",
    "remote.agents.ways.hint":
      "고정 주소는 KT를 다시 시작하면 저절로 다시 열리고 에이전트도 그대로 쓸 수 있습니다.",
    "remote.agents.way.cloudflare_quick":
      "계정 없이 시험해 보기 좋습니다. 주소가 매번 바뀌므로 다시 시작할 때마다 ChatGPT나 Claude에서 KT를 다시 추가해야 합니다.",
    "remote.agents.way.cloudflare_fixed":
      "주소가 바뀌지 않습니다. 내 도메인을 관리하는 무료 Cloudflare 계정이 필요합니다.",
    "remote.agents.way.ngrok":
      "주소가 바뀌지 않습니다. 무료 ngrok 계정이 필요하며 한 달에 요청 20,000건까지입니다.",
    "remote.agents.folderFirst": "먼저 폴더를 선택하세요.",
    "remote.agents.wayFirst": "연결 방법을 선택하세요.",
    "remote.agents.setupFirst": "먼저 위의 설정을 마치세요.",
    "remote.agents.onlyAllowed": "허용하기 전에는 아무도 들어올 수 없습니다.",
    "remote.agents.folders.title": "폴더",
    "remote.agents.folders.hint":
      "에이전트가 일하는 곳입니다. 실행하는 명령은 컴퓨터의 다른 곳에도 닿을 수 있습니다. kt mcp-serve도 같은 목록을 씁니다.",
    "remote.agents.folders.gone": "이 폴더는 더 이상 없습니다.",
    "remote.agents.folders.other": "다른 폴더…",
    "remote.agents.add.title": "에이전트 추가",
    "remote.agents.add.more": "하나 더 추가",
    "remote.agents.add.moreHint": "ChatGPT, Claude, Claude Code 등 MCP를 지원하는 에이전트.",
    "remote.agents.add.do": "단계 보기",
    "remote.agents.add.waits":
      "에이전트를 기다리는 중입니다. {time} 동안은 요청이 여기에 저절로 열리고, 그 뒤에는 이 페이지의 목록에 나타납니다.",
    "remote.agents.client.other": "기타",
    "remote.agents.other.signs": "로그인할 수 있는 에이전트에는 위 주소를 주면 됩니다. 예:",
    "remote.agents.other.key": "로그인할 수 없는 에이전트에는 키가 포함된 전용 주소를 만드세요.",
    "remote.agents.key.name": "에이전트 이름",
    "remote.agents.key.make": "주소 만들기",
    "remote.agents.key.keep":
      "이 주소를 아는 사람은 누구나 들어올 수 있습니다. 이 에이전트에게만 주세요.",
    "remote.agents.key.show": "주소 보기",
    "remote.agents.list": "허용한 에이전트",
    "remote.agents.more": "자세히",
    "remote.agents.less": "접기",
    "remote.agents.nothing": "KT가 시작된 뒤로 아직 아무것도 하지 않았습니다.",
    "remote.agents.screen": "화면 사용",
    "remote.agents.screen.hint":
      "화면을 보고 마우스와 키보드를 씁니다. 장소는 ‘컴퓨터와 브라우저’에서 고른 곳입니다.",
    "remote.agents.screen.none": "먼저 설정의 ‘컴퓨터와 브라우저’에서 장소를 고르세요.",
    "remote.agents.manage": "KT 관리",
    "remote.agents.manage.hint":
      "모든 세션을 보고 크리처를 시작하고 중지하며 메시지를 보내고 질문에 답합니다.",
    "remote.agents.refresh": "바꾼 뒤에는 ChatGPT나 Claude에서 KT의 도구를 새로 고쳐야 반영됩니다.",
    "remote.agents.chatgpt.plans":
      "ChatGPT Business, Enterprise, Edu 요금제에서는 확실히 쓸 수 있습니다. 다른 요금제에서는 +를 눌러 확인하세요. ‘Add custom MCP server’가 없으면 그 계정에서는 아직 쓸 수 없으며, 설정에서 따로 찾을 필요는 없습니다.",
    "remote.agents.chatgpt.1":
      "chatgpt.com/plugins 를 열고 +를 눌러 ‘Add custom MCP server’를 고르세요.",
    "remote.agents.chatgpt.2": "이름(예: KT)을 입력하고 위 주소를 ‘Server URL’에 붙여 넣으세요.",
    "remote.agents.chatgpt.3":
      "OAuth를 고르고 ‘I understand and want to continue’, ‘Create as a plugin’을 차례로 누르세요.",
    "remote.agents.chatgpt.4":
      "플러그인을 설치하세요. 숫자가 있는 페이지가 열리면 여기서 허용하세요.",
    "remote.agents.chatgpt.5": "대화에서 @를 입력하고 KT를 고르세요.",
    "remote.agents.claude.1":
      "claude.ai/customize/connectors 를 열고 ‘Add’를 눌러 ‘Add custom connector’를 고르세요.",
    "remote.agents.claude.2": "위 주소를 붙여 넣고 ‘Continue’, ‘Add’를 차례로 누르세요.",
    "remote.agents.claude.3":
      "‘Connect’를 누르세요. 숫자가 있는 페이지가 열리면 여기서 허용하세요.",
  },
  de: {
    "remote.agents.unused": "War noch nicht hier",
    "remote.way.openai": "Tunnel von OpenAI",
    "remote.agents.way.openai":
      "Nur für ChatGPT und ohne öffentliche Adresse. Braucht ein Konto bei der OpenAI Platform und OpenAIs Programm tunnel-client.",
    "remote.agents.openai.title": "ID des Tunnels",
    "remote.agents.openai.open": "Offen. Nur ChatGPT kommt herein, durch deinen Tunnel.",
    "remote.agents.openai.only": "Nur ChatGPT kommt herein, durch deinen Tunnel.",
    "remote.agents.openai.1":
      "Öffne chatgpt.com/plugins, drücke + und wähle „Add custom MCP server“.",
    "remote.agents.openai.2":
      "Wähle bei „Connection“ „Tunnel“ und dann deinen Tunnel, oder füge die ID oben ein.",
    "remote.agents.openai.3":
      "Wähle „I understand and want to continue“ und „Create as a plugin“, und installiere das Plugin. Tippe in einem Chat @ und wähle KT.",
    "remote.agents.setupAgain": "Neu einrichten",
    "remote.setup.tunnel.hint":
      "Lege bei OpenAI einen Tunnel und einen Schlüssel an, dann lade tunnel-client herunter und entpacke ihn:",
    "remote.setup.tunnel.id": "ID des Tunnels",
    "remote.setup.tunnel.program": "Wo tunnel-client liegt; leer lassen, wenn es im PATH ist",
    "remote.setup.tunnel.do": "Speichern",
    "remote.reason.tunnel_client_missing":
      "tunnel-client ist nicht auf diesem Computer. Du bekommst es bei github.com/openai/tunnel-client.",
    "remote.reason.tunnel_client_silent":
      "tunnel-client hat nicht geantwortet. Starte es einmal in einem Terminal, um den Grund zu sehen; macOS fragt vielleicht erst, ob es laufen darf.",
    "remote.reason.tunnel_id_invalid": "Das ist keine ID eines Tunnels. Sie beginnt mit tunnel_.",
    "remote.reason.openai_key_invalid": "Das sieht nicht nach einem Schlüssel von OpenAI aus.",
    "remote.reason.program_not_found": "Dieses Programm gibt es nicht. Gib den ganzen Pfad ein.",
    "remote.reason.openai_refused":
      "OpenAI hat den Tunnel abgelehnt ({detail}). Prüfe die ID, den Schlüssel und seine Rechte.",
    "remote.reason.openai_unreachable":
      "tunnel-client erreicht OpenAI nicht. Der Grund steht im Protokoll.",
    "remote.part.devices": "Handys und Geräte",
    "remote.part.agents": "Agenten",
    "remote.agents.intro":
      "Lass einen Agenten wie ChatGPT in Ordnern auf diesem Computer arbeiten: Dateien lesen und ändern, Befehle ausführen.",
    "remote.agents.ask.compare": "Die Seite des Agenten muss dieselbe Zahl zeigen:",
    "remote.agents.ask.here":
      "Die Anfrage kommt von einem Programm auf dem Computer, auf dem diese Seite offen ist.",
    "remote.agents.ask.host":
      "Nach eigener Angabe geht es danach zurück zu {host}. Nur die Zahl beweist es.",
    "remote.agents.ask.means":
      "Er kann dann auf diesem Computer Dateien ändern und Befehle ausführen. Lehne ab, wenn du nicht gerade einen Agenten hinzufügst.",
    "remote.agents.ask.there":
      "Antworte an dem Computer, auf dem KT läuft, oder an einem gekoppelten Gerät.",
    "remote.agents.address.title": "Adresse für Agenten",
    "remote.agents.open": "Offen. Ein Agent kommt erst herein, wenn du ihn erlaubt hast.",
    "remote.agents.checking": "KT prüft, ob wirklich niemand ohne deine Erlaubnis hineinkommt…",
    "remote.agents.quickEnds":
      "Diese Adresse endet, wenn KT oder die Verbindung endet. Entferne KT dann in ChatGPT oder Claude, füge es mit der neuen Adresse wieder hinzu und erlaube es hier noch einmal.",
    "remote.agents.ways.title": "Wie Agenten diesen Computer erreichen",
    "remote.agents.ways.hint":
      "Eine feste Adresse öffnet sich nach einem Neustart von KT von selbst wieder, und die Agenten arbeiten weiter.",
    "remote.agents.way.cloudflare_quick":
      "Ohne Konto, gut zum Ausprobieren. Die Adresse ist jedes Mal neu, deshalb musst du KT nach jedem Neustart in ChatGPT oder Claude neu hinzufügen.",
    "remote.agents.way.cloudflare_fixed":
      "Die Adresse bleibt gleich. Braucht ein kostenloses Cloudflare-Konto, das eine Domain von dir verwaltet.",
    "remote.agents.way.ngrok":
      "Die Adresse bleibt gleich. Braucht ein kostenloses ngrok-Konto; 20.000 Anfragen im Monat.",
    "remote.agents.folderFirst": "Wähle zuerst einen Ordner.",
    "remote.agents.wayFirst": "Wähle, wie Agenten diesen Computer erreichen.",
    "remote.agents.setupFirst": "Schließe zuerst die Einrichtung oben ab.",
    "remote.agents.onlyAllowed": "Niemand kommt herein, bevor du es erlaubst.",
    "remote.agents.folders.title": "Ordner",
    "remote.agents.folders.hint":
      "Hier arbeiten Agenten. Befehle, die sie ausführen, erreichen auch den Rest des Computers. kt mcp-serve benutzt dieselbe Liste.",
    "remote.agents.folders.gone": "Diesen Ordner gibt es nicht mehr.",
    "remote.agents.folders.other": "Anderer Ordner…",
    "remote.agents.add.title": "Agent hinzufügen",
    "remote.agents.add.more": "Noch ein Agent",
    "remote.agents.add.moreHint": "ChatGPT, Claude, Claude Code und andere, die MCP sprechen.",
    "remote.agents.add.do": "Schritte zeigen",
    "remote.agents.add.waits":
      "Wartet auf den Agenten. Noch {time} öffnet sich seine Frage hier von selbst, danach steht sie auf dieser Seite.",
    "remote.agents.client.other": "Andere",
    "remote.agents.other.signs":
      "Einem, der sich anmelden kann, gibst du die Adresse oben. Zum Beispiel:",
    "remote.agents.other.key":
      "Für einen, der sich nicht anmelden kann, legst du eine eigene Adresse mit einem Schlüssel darin an.",
    "remote.agents.key.name": "Name des Agenten",
    "remote.agents.key.make": "Adresse anlegen",
    "remote.agents.key.keep":
      "Wer diese Adresse hat, kommt herein. Gib sie nur diesem einen Agenten.",
    "remote.agents.key.show": "Adresse zeigen",
    "remote.agents.list": "Erlaubte Agenten",
    "remote.agents.more": "Details",
    "remote.agents.less": "Weniger",
    "remote.agents.nothing": "Seit KT läuft, hat er noch nichts getan.",
    "remote.agents.screen": "Einen Bildschirm benutzen",
    "remote.agents.screen.hint":
      "Er sieht einen Bildschirm und benutzt Maus und Tastatur, an den unter „Computer und Browser“ gewählten Orten.",
    "remote.agents.screen.none":
      "Wähle zuerst in den Einstellungen unter „Computer und Browser“ einen Ort.",
    "remote.agents.manage": "KT verwalten",
    "remote.agents.manage.hint":
      "Er sieht jede Sitzung, startet Kreaturen und hält sie an, schreibt ihnen und beantwortet ihre Fragen.",
    "remote.agents.refresh":
      "Lade nach einer Änderung die Werkzeuge von KT in ChatGPT oder Claude neu, sonst sieht er sie nicht.",
    "remote.agents.chatgpt.plans":
      "Geht sicher mit ChatGPT Business, Enterprise und Edu. Bei anderen Tarifen drücke + und sieh nach: Ohne „Add custom MCP server“ kann dein Konto es noch nicht; in den Einstellungen musst du nicht suchen.",
    "remote.agents.chatgpt.1":
      "Öffne chatgpt.com/plugins, drücke + und wähle „Add custom MCP server“.",
    "remote.agents.chatgpt.2":
      "Gib einen Namen ein, zum Beispiel KT, und füge die Adresse oben bei „Server URL“ ein.",
    "remote.agents.chatgpt.3":
      "Wähle OAuth, dann „I understand and want to continue“ und „Create as a plugin“.",
    "remote.agents.chatgpt.4":
      "Installiere das Plugin. Eine Seite mit einer Zahl öffnet sich; erlaube den Zugriff hier.",
    "remote.agents.chatgpt.5": "Tippe in einem Chat @ und wähle KT.",
    "remote.agents.claude.1":
      "Öffne claude.ai/customize/connectors, drücke „Add“ und wähle „Add custom connector“.",
    "remote.agents.claude.2": "Füge die Adresse oben ein, drücke „Continue“, dann „Add“.",
    "remote.agents.claude.3":
      "Drücke „Connect“. Eine Seite mit einer Zahl öffnet sich; erlaube den Zugriff hier.",
  },
}
