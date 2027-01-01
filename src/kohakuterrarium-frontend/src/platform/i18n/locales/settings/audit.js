/** The words of the audit page: a finding's title and meaning, and its button. */
export default {
  en: {
    "audit.section": "Security check",
    "audit.desc":
      "What this KohakuTerrarium leaves open. It only tells you; nothing here is blocked.",
    "audit.noneForOthers": "Nothing is open to other people.",
    "audit.level.others": "Other people can use this",
    "audit.level.owner": "Only concerns you",
    "audit.more": "{n} more",
    "audit.brought": "came with KohakuTerrarium",
    "audit.silent": "{node} did not answer, so nothing is known about it.",
    "audit.coming": "{node} takes long to answer; what it leaves open appears here.",
    "audit.failed": "The list could not be read.",
    "audit.fix.remote": "Open the settings",
    "audit.fix.login": "Set up a login",
    "audit.fix.machines_off": "Switch off",
    "audit.fix.machines": "Open Machines",
    "audit.fix.lab_guide": "Set up encryption",
    "audit.fix.invite_only": "Invitation only",
    "audit.fix.ask": "Ask first",
    "audit.fix.library": "Open the list",
    "audit.fix.session": "Open session",
    "audit.fix.forget": "Ask again",
    "audit.fix.accounts": "Open the accounts",
    "audit.fix.remove_device": "Remove",
    "audit.reach.no_login.title": "Other computers can open KohakuTerrarium without a login",
    "audit.reach.no_login.meaning":
      "It listens on {address}. Anyone who can reach this address can run commands on this computer. If this computer has a public IP address, that is everyone on the internet: typing the address is enough.",
    "audit.reach.tunnel.title": "A tunnel is open: this computer can be reached from the internet",
    "audit.reach.tunnel.meaning":
      "At {address} only paired devices get in ({devices} so far). Each of them can do what you can do here, the terminal too.",
    "audit.reach.agents.title": "Agents elsewhere can use this computer",
    "audit.reach.agents.meaning":
      "Only agents you allowed get in at {address} ({agents} so far). They can change files and run commands on this computer.",
    "audit.reach.home.title": "Paired devices on your own network can use this computer",
    "audit.reach.home.meaning":
      "At {address} only paired devices get in ({devices} so far). Each of them can do what you can do here, the terminal too.",
    "audit.devices.unused.title": "Paired devices not used for {days} days",
    "audit.devices.unused.meaning":
      "They can still get in. The date is the last use; remove a device you no longer have.",
    "audit.accounts.full.title": ({ count }) =>
      `${count} account${Number(count) === 1 ? "" : "s"} besides the administrators may do everything here`,
    "audit.accounts.full.meaning":
      "They can run commands and in effect read everything on this computer. A limited account gets only the folders you name.",
    "audit.accounts.unsaved_logins.title": ({ count }) =>
      `The disk is full: ${count} login${Number(count) === 1 ? " is" : "s are"} not saved`,
    "audit.accounts.unsaved_logins.meaning":
      "They work until KohakuTerrarium stops; after that these people log in again. Free some space, then they are saved by themselves.",
    "audit.level.note": "Only for your information",
    "audit.level.chosen": "Follows from your settings",
    "audit.reach.page_refused.title": "Refused: requests from the website {page} ({count})",
    "audit.reach.page_refused.meaning":
      "It is the website that was refused last since KohakuTerrarium started. If it is yours, allow it with a code under Phone and remote.",
    "audit.reach.let_in.title": "KohakuTerrarium answers at {name} without a login",
    "audit.reach.let_in.meaning":
      "You let this address in. Whoever your own proxy lets through there can run commands on this computer.",
    "audit.reach.public_allowed.title":
      "Requests from the internet and from websites are answered without a login",
    "audit.reach.public_allowed.meaning":
      "“I protect it myself” is chosen. Whoever your tunnel or proxy lets through, and a website open in a browser on this computer, can run commands here.",
    "audit.reach.token_local.title": "This computer is not asked for the server token",
    "audit.reach.token_local.meaning":
      "Requests from this computer are answered without it, also those from a website open in a browser here. Other computers need the token.",
    "audit.settings.unread.title": "Settings with a value that KohakuTerrarium does not know",
    "audit.settings.unread.meaning":
      "They are ignored. After each one you see the values it accepts: correct it where KohakuTerrarium is started, or in config.toml, and start it again.",
    "audit.settings.login_kept.title":
      "config.toml cannot be read: the login settings it had before go on",
    "audit.settings.login_kept.meaning":
      "{fault}. Correct the file and start KohakuTerrarium again.",
    "audit.settings.login_unknown.title":
      "config.toml cannot be read: KohakuTerrarium answers only this computer",
    "audit.settings.login_unknown.meaning":
      "{fault}. The file says who may come in. Once it is correct, other devices get in again by themselves.",
    "audit.settings.damaged.title": "Settings files that KohakuTerrarium could not fully read",
    "audit.settings.damaged.meaning":
      "A changed setting starts a new file. What was in the old one is kept under these names: copy back what you need, then delete the kept file and it is no longer listed here.",
    "audit.accounts.open_registration.title": "Anyone who can open the page can make an account",
    "audit.accounts.open_registration.meaning":
      "Registration is open. With an invitation link you decide who joins.",
    "audit.reach.machines.title": "Other machines can join at an address on your network",
    "audit.reach.machines.meaning":
      "At {address} a machine gets in only with the pass code. Creatures can then run there, with their conversations and the model logins they need. Creatures on other machines now: {creatures}; they go on there when you switch this off.",
    "audit.reach.machines_afar.title": "Paired computers can come in from other networks",
    "audit.reach.machines_afar.meaning":
      "At {address} a computer gets in only with a key that somebody here allowed; the page of KT is not there. Paired: {machines}. Creatures can run on them, with their conversations and the model logins they need.",
    "audit.lab.unencrypted.title": "Machines connected without encryption",
    "audit.lab.unencrypted.meaning":
      "Others on the network between can read what is sent: the laboratory token, conversations and model logins. This does not matter inside a VPN.",
    "audit.approvals.off.title": "New sessions do not ask before creatures change something",
    "audit.approvals.off.meaning": "Files are changed and commands run without asking you.",
    "audit.creatures.free.title": "Running creatures that change things without asking",
    "audit.creatures.free.meaning": "They change files and run commands without asking you.",
    "audit.approvals.remembered.title": "Tools you always allow",
    "audit.approvals.remembered.meaning": "In these sessions the tool is no longer asked about.",
    "audit.packages.full_access.title": "Installed packages can do everything KohakuTerrarium can",
    "audit.packages.full_access.meaning":
      "Their code runs without a limit, also with your keys and files. Keep only the ones you trust.",
    "audit.packages.untried.title": "Packages not tried with this version",
    "audit.packages.untried.meaning":
      "Their authors have not tried them with this KohakuTerrarium. They may work all the same; look for an update when something is wrong.",
    "audit.sandbox.commands.title": "The sandbox does not hold back commands on this computer",
    "audit.sandbox.commands.meaning":
      "Only macOS and newer Linux can confine a command. Here the sandbox checks the file and web tools, but not what a shell command does.",
    "audit.browser.own_servers.title": "Browsers that may open KohakuTerrarium itself",
    "audit.browser.own_servers.meaning":
      "A web page the creature visits could then control KohakuTerrarium. Turn allow_host_api off in the options of the browser plugin.",
  },
  "zh-TW": {
    "audit.section": "安全檢查",
    "audit.desc": "這個 KohakuTerrarium 現在開放了什麼。這裡只告訴你，不會擋下任何東西。",
    "audit.noneForOthers": "沒有開放給別人。",
    "audit.level.others": "別人能使用",
    "audit.level.owner": "只和你自己有關",
    "audit.more": "還有 {n} 個",
    "audit.brought": "隨 KohakuTerrarium 附上",
    "audit.silent": "{node} 沒有回應，不知道它開放了什麼。",
    "audit.coming": "{node} 回應很慢，它開放了什麼稍後會出現在這裡。",
    "audit.failed": "讀不到清單。",
    "audit.fix.remote": "開啟設定",
    "audit.fix.login": "設定登入",
    "audit.fix.machines_off": "關掉",
    "audit.fix.machines": "打開「電腦」頁",
    "audit.fix.lab_guide": "設定加密",
    "audit.fix.invite_only": "改成只限邀請",
    "audit.fix.ask": "改成先問",
    "audit.fix.library": "看清單",
    "audit.fix.session": "打開對話",
    "audit.fix.forget": "再次詢問",
    "audit.fix.accounts": "查看帳號",
    "audit.fix.remove_device": "移除",
    "audit.reach.no_login.title": "沒有登入，別的電腦也能打開 KohakuTerrarium",
    "audit.reach.no_login.meaning":
      "它在 {address} 等候連線。連得到這個位址的人，都能在這台電腦上執行指令。如果這台電腦有公開的 IP 位址，網路上任何人都算在內：輸入位址就進得來。",
    "audit.reach.tunnel.title": "有 tunnel 開著：網際網路連得到這台電腦",
    "audit.reach.tunnel.meaning":
      "在 {address}，只有配對過的裝置進得來（目前 {devices} 台）。它們能做你在這裡能做的所有事，也包括終端機。",
    "audit.reach.agents.title": "外面的 agent 能使用這台電腦",
    "audit.reach.agents.meaning":
      "在 {address}，只有你允許過的 agent 進得來（目前 {agents} 個）。它們能在這台電腦上修改檔案、執行指令。",
    "audit.reach.home.title": "你自己網路裡配對過的裝置能使用這台電腦",
    "audit.reach.home.meaning":
      "在 {address}，只有配對過的裝置進得來（目前 {devices} 台）。它們能做你在這裡能做的所有事，也包括終端機。",
    "audit.devices.unused.title": "{days} 天沒有用過的配對裝置",
    "audit.devices.unused.meaning":
      "它們仍然進得來。日期是上次使用的時間；已經不在你手上的裝置，請移除。",
    "audit.accounts.full.title": "除了管理員，還有 {count} 個帳號能在這裡做所有事",
    "audit.accounts.full.meaning":
      "它們能執行指令，實際上讀得到這台電腦上的所有內容。受限的帳號只碰得到你指定的資料夾。",
    "audit.accounts.unsaved_logins.title": "硬碟滿了：有 {count} 個登入狀態沒存下來",
    "audit.accounts.unsaved_logins.meaning":
      "它們在 KohakuTerrarium 停止前都有效，之後這些人要重新登入。清出一些空間，它們就會自動存下來。",
    "audit.level.note": "只是讓你知道",
    "audit.level.chosen": "依照你的設定",
    "audit.reach.page_refused.title": "已拒絕：網站 {page} 的請求（{count} 個）",
    "audit.reach.page_refused.meaning":
      "這是 KohakuTerrarium 啟動後最近一次被拒絕的網站。如果是你自己的，請在「手機與遠端」用代碼允許它。",
    "audit.reach.let_in.title": "在 {name} 這個網址，不用登入就能使用 KohakuTerrarium",
    "audit.reach.let_in.meaning":
      "你放行了這個網址。你的 proxy 讓誰從這裡進來，誰就能在這台電腦上執行指令。",
    "audit.reach.public_allowed.title": "來自網際網路和其他網站的請求不用登入就會得到回應",
    "audit.reach.public_allowed.meaning":
      "你選了「我已自行保護」。你的 tunnel 或 proxy 放進來的人，以及這台電腦瀏覽器裡開著的網站，都能在這裡執行指令。",
    "audit.reach.token_local.title": "這台電腦不用伺服器 token",
    "audit.reach.token_local.meaning":
      "從這台電腦發出的請求不用 token 就會回應，這裡瀏覽器開著的網站也一樣。別的電腦需要 token。",
    "audit.settings.unread.title": "有些設定的值 KohakuTerrarium 看不懂",
    "audit.settings.unread.meaning":
      "這些設定會被當作沒有設定。後面是可以用的值：到啟動 KohakuTerrarium 的地方或 config.toml 改好，再重新啟動。",
    "audit.settings.login_kept.title": "讀不到 config.toml：登入設定照先前的繼續用",
    "audit.settings.login_kept.meaning": "{fault}。請把檔案改好，再重新啟動 KohakuTerrarium。",
    "audit.settings.login_unknown.title": "讀不到 config.toml：KohakuTerrarium 現在只回應這台電腦",
    "audit.settings.login_unknown.meaning":
      "{fault}。誰可以進來寫在這個檔案裡。改好之後，其他裝置就能自動再連進來。",
    "audit.settings.damaged.title": "KohakuTerrarium 沒能完整讀懂的設定檔",
    "audit.settings.damaged.meaning":
      "改設定時會寫一份新的檔案。原本的內容還在，用下面的名稱保存著：需要的部分複製回去，再把保存的檔案刪掉，這裡就不會再列出。",
    "audit.accounts.open_registration.title": "能打開頁面的人都能自己註冊帳號",
    "audit.accounts.open_registration.meaning": "註冊是開放的。改用邀請連結，就由你決定誰能加入。",
    "audit.reach.machines.title": "別的電腦可以從你網路上的一個網址加入",
    "audit.reach.machines.meaning":
      "在 {address}，電腦要有通行碼才進得來。之後生物可以在上面跑，帶著它們的對話和需要的模型登入資料。現在別的電腦上有 {creatures} 隻生物；關掉後它們會在那邊繼續。",
    "audit.reach.machines_afar.title": "配對過的電腦可以從別的網路加入",
    "audit.reach.machines_afar.meaning":
      "在 {address}，只有這裡允許過的電腦進得來；從那裡打不開 KT 的網頁。已配對：{machines} 台。生物可以在那些電腦上跑，帶著它們的對話和需要的模型登入。",
    "audit.lab.unencrypted.title": "沒加密就連上的電腦",
    "audit.lab.unencrypted.meaning":
      "同一個網路裡的其他人看得到傳的內容：實驗室 token、對話和模型登入資料。走 VPN 就沒關係。",
    "audit.approvals.off.title": "新的對話裡，生物改東西不會先問你",
    "audit.approvals.off.meaning": "它們會直接改檔案、執行指令，不會先問你。",
    "audit.creatures.free.title": "這些正在跑的生物不問就改東西",
    "audit.creatures.free.meaning": "它們會直接改檔案、執行指令，不會先問你。",
    "audit.approvals.remembered.title": "你設為一律允許的工具",
    "audit.approvals.remembered.meaning": "在這些對話裡，用這個工具時不會再問你。",
    "audit.packages.full_access.title": "安裝的套件能做 KohakuTerrarium 能做的所有事",
    "audit.packages.full_access.meaning":
      "它們的程式碼沒有限制，也用得到你的金鑰和檔案。只留下你信任的。",
    "audit.packages.untried.title": "還沒用這個版本試過的套件",
    "audit.packages.untried.meaning":
      "作者還沒有用這個版本的 KohakuTerrarium 試過，可能照樣能用；用起來怪怪的話，先更新它。",
    "audit.sandbox.commands.title": "沙盒在這台電腦上管不住指令",
    "audit.sandbox.commands.meaning":
      "只有 macOS 和較新的 Linux 能限制一個指令。在這裡，沙盒會檢查檔案和網頁工具，但管不到 shell 指令做的事。",
    "audit.browser.own_servers.title": "能打開 KohakuTerrarium 自己的瀏覽器",
    "audit.browser.own_servers.meaning":
      "生物看的網頁可能因此控制 KohakuTerrarium。可以在瀏覽器外掛的選項裡關掉 allow_host_api。",
  },
  "zh-CN": {
    "audit.section": "安全检查",
    "audit.desc": "这个 KohakuTerrarium 现在开放了什么。这里只告诉你，不会拦截任何东西。",
    "audit.noneForOthers": "没有开放给别人。",
    "audit.level.others": "别人能用到",
    "audit.level.owner": "只和你自己有关",
    "audit.more": "还有 {n} 个",
    "audit.brought": "随 KohakuTerrarium 附带",
    "audit.silent": "{node} 没有响应，不知道它开放了什么。",
    "audit.coming": "{node} 响应很慢，它开放了什么稍后会出现在这里。",
    "audit.failed": "无法读取列表。",
    "audit.fix.remote": "打开设置",
    "audit.fix.login": "设置登录",
    "audit.fix.machines_off": "关掉",
    "audit.fix.machines": "打开“机器”",
    "audit.fix.lab_guide": "设置加密",
    "audit.fix.invite_only": "改为仅限邀请",
    "audit.fix.ask": "改为先问",
    "audit.fix.library": "查看列表",
    "audit.fix.session": "打开对话",
    "audit.fix.forget": "再次询问",
    "audit.fix.accounts": "查看账号",
    "audit.fix.remove_device": "移除",
    "audit.reach.no_login.title": "其他电脑无需登录即可打开 KohakuTerrarium",
    "audit.reach.no_login.meaning":
      "它在 {address} 上等待连接。能连到这个地址的人，都能在这台电脑上执行命令。如果这台电脑有公网 IP 地址，那就是互联网上的所有人：输入地址就能进来。",
    "audit.reach.tunnel.title": "隧道已开启：可从公网访问这台电脑",
    "audit.reach.tunnel.meaning":
      "在 {address}，只有配对过的设备进得来（目前 {devices} 台）。它们能做你在这里能做的所有事，也包括终端。",
    "audit.reach.agents.title": "外面的 Agent 能使用这台电脑",
    "audit.reach.agents.meaning":
      "在 {address}，只有你允许过的 Agent 进得来（目前 {agents} 个）。它们能在这台电脑上修改文件、执行命令。",
    "audit.reach.home.title": "你自己网络里配对过的设备能使用这台电脑",
    "audit.reach.home.meaning":
      "在 {address}，只有配对过的设备进得来（目前 {devices} 台）。它们能做你在这里能做的所有事，也包括终端。",
    "audit.devices.unused.title": "{days} 天没有用过的配对设备",
    "audit.devices.unused.meaning":
      "它们仍然进得来。日期是上次使用的时间；已经不在你手上的设备，请移除。",
    "audit.accounts.full.title": "除了管理员，还有 {count} 个账号能在这里做所有事",
    "audit.accounts.full.meaning":
      "它们能执行命令，实际上能读到这台电脑上的所有内容。受限的账号只能接触你指定的文件夹。",
    "audit.accounts.unsaved_logins.title": "磁盘满了：{count} 个登录没有保存",
    "audit.accounts.unsaved_logins.meaning":
      "它们在 KohakuTerrarium 停止前都有效，之后这些人要重新登录。腾出一些空间，它们就会自动保存。",
    "audit.level.note": "只是让你知道",
    "audit.level.chosen": "依照你的设置",
    "audit.reach.page_refused.title": "已拒绝：网站 {page} 的请求（{count} 个）",
    "audit.reach.page_refused.meaning":
      "这是 KohakuTerrarium 启动后最近一次被拒绝的网站。如果是你自己的，请在“手机与远程”用配对码允许它。",
    "audit.reach.let_in.title": "在 {name} 这个网址，不用登录就能使用 KohakuTerrarium",
    "audit.reach.let_in.meaning":
      "你放行了这个网址。你的反向代理让谁从这里进来，谁就能在这台电脑上执行命令。",
    "audit.reach.public_allowed.title": "来自互联网和其他网站的请求不用登录就会得到响应",
    "audit.reach.public_allowed.meaning":
      "你选了“我已自行保护”。你的隧道或反向代理放进来的人，以及这台电脑的浏览器里开着的网站，都能在这里执行命令。",
    "audit.reach.token_local.title": "这台电脑不需要服务器 Token",
    "audit.reach.token_local.meaning":
      "本机发出的请求无需 Token 即可获得响应，本机浏览器中打开的其他网站也不例外。其他电脑仍需 Token。",
    "audit.settings.unread.title": "有些设置的值 KohakuTerrarium 看不懂",
    "audit.settings.unread.meaning":
      "这些设置会被当作没有设置。后面是可以用的值：到启动 KohakuTerrarium 的地方或 config.toml 改好，再重启。",
    "audit.settings.login_kept.title": "读不到 config.toml：登录设置按先前的继续用",
    "audit.settings.login_kept.meaning": "{fault}。请把文件改好，再重启 KohakuTerrarium。",
    "audit.settings.login_unknown.title": "读不到 config.toml：KohakuTerrarium 现在只响应这台电脑",
    "audit.settings.login_unknown.meaning":
      "{fault}。谁可以进来写在这个文件里。改好之后，其他设备就能自动再连进来。",
    "audit.settings.damaged.title": "KohakuTerrarium 未能完整解析的配置文件",
    "audit.settings.damaged.meaning":
      "更改设置时会写一份新的文件。原来的内容还在，用下面的名称保存着：把需要的部分复制回去，再删掉保存的文件，这里就不会再列出。",
    "audit.accounts.open_registration.title": "能打开页面的人都能自己注册账号",
    "audit.accounts.open_registration.meaning": "注册是开放的。改用邀请链接，就由你决定谁能加入。",
    "audit.reach.machines.title": "别的机器可以从你网络上的一个地址加入",
    "audit.reach.machines.meaning":
      "在 {address}，机器要有通行码才进得来。之后生物可以在那里运行，带着它们的对话和需要的模型登录。别的机器上现在有 {creatures} 只生物；关掉后它们会在那边继续。",
    "audit.reach.machines_afar.title": "配对过的电脑可以从别的网络加入",
    "audit.reach.machines_afar.meaning":
      "在 {address}，只有这里允许过、拿着密钥的电脑进得来；从那里打不开 KT 的网页。已配对 {machines} 台。生物可以在那些电脑上运行，带着它们的对话和需要的模型登录。",
    "audit.lab.unencrypted.title": "未加密连接的机器",
    "audit.lab.unencrypted.meaning":
      "途经网络上的其他人能读到传输的内容：实验室的 Token、对话和模型的登录信息。在 VPN 里则没有影响。",
    "audit.approvals.off.title": "新对话里，生物改东西前不会先问",
    "audit.approvals.off.meaning": "它们会直接修改文件、执行命令，不会先问你。",
    "audit.creatures.free.title": "这些正在运行的生物不问就改东西",
    "audit.creatures.free.meaning": "它们会直接修改文件、执行命令，不会先问你。",
    "audit.approvals.remembered.title": "你设为始终允许的工具",
    "audit.approvals.remembered.meaning": "在这些对话里，使用这个工具时不会再问你。",
    "audit.packages.full_access.title": "已安装的扩展包能做 KohakuTerrarium 能做的所有事",
    "audit.packages.full_access.meaning":
      "它们的代码没有限制，也能用到你的密钥和文件。只留下你信任的。",
    "audit.packages.untried.title": "未在此版本试过的扩展包",
    "audit.packages.untried.meaning":
      "作者还没有用这个版本的 KohakuTerrarium 试过，可能照样能用；用起来不对劲时，先更新它。",
    "audit.sandbox.commands.title": "当前电脑上的沙箱无法限制命令",
    "audit.sandbox.commands.meaning":
      "只有 macOS 和较新的 Linux 能限制命令。在这里，沙箱会检查文件和网页工具，但管不到 shell 命令做的事。",
    "audit.browser.own_servers.title": "能打开 KohakuTerrarium 自己的浏览器",
    "audit.browser.own_servers.meaning":
      "生物浏览的网页可能因此控制 KohakuTerrarium。可以在浏览器插件的选项里关掉 allow_host_api。",
  },
  ja: {
    "audit.section": "セキュリティチェック",
    "audit.desc":
      "この KohakuTerrarium で開放されている項目の一覧です。お知らせするだけで、何もブロックしません。",
    "audit.noneForOthers": "ほかの人に開放されているものはありません。",
    "audit.level.others": "ほかの人が使えます",
    "audit.level.owner": "自分だけに関係します",
    "audit.more": "ほか {n} 件",
    "audit.brought": "KohakuTerrarium に同梱",
    "audit.silent": "{node} から応答がないため、状態がわかりません。",
    "audit.coming": "{node} の応答に時間がかかっています。状態はここに表示されます。",
    "audit.failed": "一覧を読み込めませんでした。",
    "audit.fix.remote": "設定を開く",
    "audit.fix.login": "ログインを設定",
    "audit.fix.machines_off": "オフにする",
    "audit.fix.machines": "「マシン」を開く",
    "audit.fix.lab_guide": "暗号化を設定",
    "audit.fix.invite_only": "招待制にする",
    "audit.fix.ask": "先に確認する",
    "audit.fix.library": "一覧を開く",
    "audit.fix.session": "セッションを開く",
    "audit.fix.forget": "もう一度確認する",
    "audit.fix.accounts": "アカウントを開く",
    "audit.fix.remove_device": "削除",
    "audit.reach.no_login.title":
      "ログインなしで、ほかのコンピューターから KohakuTerrarium を開けます",
    "audit.reach.no_login.meaning":
      "{address} で待ち受けています。このアドレスにアクセスできる人は誰でも、このコンピューターでコマンドを実行できます。グローバル IP アドレスがある場合は、インターネット上の誰でもです。アドレスを入力するだけで入れます。",
    "audit.reach.tunnel.title":
      "トンネルが開いています：インターネットからこのコンピューターにアクセスできます",
    "audit.reach.tunnel.meaning":
      "{address} に入れるのはペアリングしたデバイスだけです（現在 {devices} 台）。どのデバイスも、ターミナルを含めてここでできることをすべて行えます。",
    "audit.reach.agents.title": "外部のエージェントがこのコンピューターを使えます",
    "audit.reach.agents.meaning":
      "{address} に入れるのは許可したエージェントだけです（現在 {agents} 件）。このコンピューターでファイルの変更とコマンドの実行ができます。",
    "audit.reach.home.title":
      "自分のネットワーク内のペアリングしたデバイスが、このコンピューターを使えます",
    "audit.reach.home.meaning":
      "{address} に入れるのはペアリングしたデバイスだけです（現在 {devices} 台）。どのデバイスも、ターミナルを含めてここでできることをすべて行えます。",
    "audit.devices.unused.title": "{days} 日間使われていないペアリング済みのデバイス",
    "audit.devices.unused.meaning":
      "今でも入れます。日付は最後に使った日です。もう手元にないデバイスは削除してください。",
    "audit.accounts.full.title":
      "管理者以外の {count} 件のアカウントが、ここですべての操作を行えます",
    "audit.accounts.full.meaning":
      "コマンドを実行でき、実質的にこのコンピューターのすべての内容を読めます。制限付きアカウントが使えるのは、指定したフォルダーだけです。",
    "audit.accounts.unsaved_logins.title":
      "ディスクがいっぱいです：{count} 件のログインを保存できていません",
    "audit.accounts.unsaved_logins.meaning":
      "KohakuTerrarium を止めるまでは有効ですが、その後は再ログインが必要です。空き容量を作ると、自動で保存されます。",
    "audit.level.note": "参考情報です",
    "audit.level.chosen": "設定どおりの状態です",
    "audit.reach.page_refused.title": "拒否しました：サイト {page} からのリクエスト（{count} 件）",
    "audit.reach.page_refused.meaning":
      "KohakuTerrarium の起動後、最後に拒否されたサイトです。自分のサイトなら「スマホとリモート」でコードを使って許可してください。",
    "audit.reach.let_in.title": "KohakuTerrarium は {name} でログインなしに応答します",
    "audit.reach.let_in.meaning":
      "このアドレスを通すことにしました。自分のプロキシがそこで通した人は、このコンピューターでコマンドを実行できます。",
    "audit.reach.public_allowed.title":
      "インターネットやほかのサイトからのリクエストにログインなしで応答します",
    "audit.reach.public_allowed.meaning":
      "「自分で保護している」が選ばれています。トンネルやプロキシが通した人と、このコンピューターのブラウザーで開いているサイトは、ここでコマンドを実行できます。",
    "audit.reach.token_local.title": "このコンピューターではサーバートークンを求めません",
    "audit.reach.token_local.meaning":
      "このコンピューターからのリクエストには、ここのブラウザーで開いているサイトのものも含めて、トークンなしで応答します。ほかのコンピューターにはトークンが必要です。",
    "audit.settings.unread.title": "KohakuTerrarium が理解できない値の設定があります",
    "audit.settings.unread.meaning":
      "設定されていないものとして扱います。それぞれの後ろに、使える値を表示しています。KohakuTerrarium を起動する場所か config.toml で直して、もう一度起動してください。",
    "audit.settings.login_kept.title":
      "config.toml を読めません：ログインの設定は以前のものを使い続けます",
    "audit.settings.login_kept.meaning":
      "{fault}。ファイルを直してから、KohakuTerrarium をもう一度起動してください。",
    "audit.settings.login_unknown.title":
      "config.toml を読めません：KohakuTerrarium はこのコンピューターにだけ応答します",
    "audit.settings.login_unknown.meaning":
      "{fault}。誰が入れるかはこのファイルに書かれています。直すと、ほかのデバイスは自動的にまた入れるようになります。",
    "audit.settings.damaged.title": "KohakuTerrarium が完全には読めなかった設定ファイル",
    "audit.settings.damaged.meaning":
      "設定を変更すると新しいファイルになります。元の内容は次の名前で残っています。必要な部分を戻してから残っているファイルを削除すると、ここには表示されなくなります。",
    "audit.accounts.open_registration.title": "ページを開ける人は誰でもアカウントを作れます",
    "audit.accounts.open_registration.meaning":
      "登録が開放されています。招待リンクを使えば、誰が参加するかを決められます。",
    "audit.reach.machines.title": "ほかのマシンが、自分のネットワーク上のアドレスから参加できます",
    "audit.reach.machines.meaning":
      "{address} に入れるのは、パスコードを持つマシンだけです。そこでクリーチャーが、会話と必要なモデルのログイン情報を使って動けるようになります。今ほかのマシンにいるクリーチャー：{creatures}。オフにしてもそこで動き続けます。",
    "audit.reach.machines_afar.title":
      "ペアリング済みのコンピューターが、ほかのネットワークから参加できます",
    "audit.reach.machines_afar.meaning":
      "{address} に入れるのは、ここで許可された鍵を持つコンピューターだけです。KT のページはそこにはありません。ペアリング済み：{machines} 台。生物は会話と必要なモデルのログイン情報を持ってそこで動けます。",
    "audit.lab.unencrypted.title": "暗号化なしで接続しているマシン",
    "audit.lab.unencrypted.meaning":
      "途中のネットワークにいる人が、ラボのトークン、会話、モデルのログイン情報など、送られる内容を読めます。VPN の中であれば問題ありません。",
    "audit.approvals.off.title": "新しいセッションでは、クリーチャーが変更の前に確認しません",
    "audit.approvals.off.meaning": "確認なしでファイルを変更し、コマンドを実行します。",
    "audit.creatures.free.title": "実行中のクリーチャーのうち、確認せずに変更するもの",
    "audit.creatures.free.meaning": "確認なしでファイルを変更し、コマンドを実行します。",
    "audit.approvals.remembered.title": "常に許可しているツール",
    "audit.approvals.remembered.meaning":
      "これらのセッションでは、このツールについて確認しなくなっています。",
    "audit.packages.full_access.title":
      "インストール済みパッケージは KohakuTerrarium と同じことがすべてできます",
    "audit.packages.full_access.meaning":
      "コードは制限なしで動き、キーやファイルも使えます。信頼できるものだけを残してください。",
    "audit.packages.untried.title": "このバージョンで試されていないパッケージ",
    "audit.packages.untried.meaning":
      "作者がこの KohakuTerrarium でまだ試していません。そのまま動くこともあります。おかしいときは、更新がないか確認してください。",
    "audit.sandbox.commands.title":
      "このコンピューターでは、サンドボックスがコマンドを制限できません",
    "audit.sandbox.commands.meaning":
      "コマンドを閉じ込められるのは macOS と新しい Linux だけです。ここではファイルと Web のツールは確認しますが、シェルコマンドの動作までは確認しません。",
    "audit.browser.own_servers.title": "KohakuTerrarium 自身を開けるブラウザー",
    "audit.browser.own_servers.meaning":
      "クリーチャーが見る Web ページから KohakuTerrarium を操作されるおそれがあります。ブラウザープラグインのオプションで allow_host_api をオフにできます。",
  },
  ko: {
    "audit.section": "보안 점검",
    "audit.desc":
      "이 KohakuTerrarium이 지금 열어 둔 것입니다. 알려 주기만 하며 아무것도 막지 않습니다.",
    "audit.noneForOthers": "다른 사람에게 열린 것이 없습니다.",
    "audit.level.others": "다른 사람이 쓸 수 있음",
    "audit.level.owner": "나에게만 해당됨",
    "audit.more": "{n}개 더",
    "audit.brought": "KohakuTerrarium에 포함됨",
    "audit.silent": "{node}이(가) 응답하지 않아 상태를 알 수 없습니다.",
    "audit.coming": "{node}의 응답이 늦어지고 있습니다. 상태는 여기에 표시됩니다.",
    "audit.failed": "목록을 읽지 못했습니다.",
    "audit.fix.remote": "설정 열기",
    "audit.fix.login": "로그인 설정",
    "audit.fix.machines_off": "끄기",
    "audit.fix.machines": "컴퓨터 페이지 열기",
    "audit.fix.lab_guide": "암호화 설정",
    "audit.fix.invite_only": "초대받은 사람만",
    "audit.fix.ask": "먼저 묻기",
    "audit.fix.library": "목록 열기",
    "audit.fix.session": "세션 열기",
    "audit.fix.forget": "다시 묻기",
    "audit.fix.accounts": "계정 열기",
    "audit.fix.remove_device": "제거",
    "audit.reach.no_login.title": "로그인 없이 다른 컴퓨터에서 KohakuTerrarium을 열 수 있습니다",
    "audit.reach.no_login.meaning":
      "{address}에서 연결을 기다립니다. 이 주소에 닿는 사람은 누구나 이 컴퓨터에서 명령을 실행할 수 있습니다. 공인 IP 주소가 있다면 인터넷의 모든 사람이 해당됩니다. 주소만 입력하면 들어올 수 있습니다.",
    "audit.reach.tunnel.title": "터널이 열려 있습니다: 인터넷에서 이 컴퓨터에 접근할 수 있습니다",
    "audit.reach.tunnel.meaning":
      "{address}에는 페어링한 기기만 들어올 수 있습니다(현재 {devices}대). 각 기기는 터미널을 포함해 여기서 할 수 있는 모든 일을 할 수 있습니다.",
    "audit.reach.agents.title": "외부 에이전트가 이 컴퓨터를 사용할 수 있습니다",
    "audit.reach.agents.meaning":
      "{address}에는 허용한 에이전트만 들어올 수 있습니다(현재 {agents}개). 이 컴퓨터에서 파일을 고치고 명령을 실행할 수 있습니다.",
    "audit.reach.home.title": "내 네트워크에서 페어링한 기기가 이 컴퓨터를 사용할 수 있습니다",
    "audit.reach.home.meaning":
      "{address}에는 페어링한 기기만 들어올 수 있습니다(현재 {devices}대). 각 기기는 터미널을 포함해 여기서 할 수 있는 모든 일을 할 수 있습니다.",
    "audit.devices.unused.title": "{days}일 동안 사용하지 않은 페어링 기기",
    "audit.devices.unused.meaning":
      "아직 들어올 수 있습니다. 날짜는 마지막으로 사용한 날입니다. 더 이상 갖고 있지 않은 기기는 제거하세요.",
    "audit.accounts.full.title": "관리자 외에 계정 {count}개가 여기서 모든 일을 할 수 있습니다",
    "audit.accounts.full.meaning":
      "명령을 실행할 수 있고 사실상 이 컴퓨터의 모든 내용을 읽을 수 있습니다. 제한된 계정은 지정한 폴더만 사용합니다.",
    "audit.accounts.unsaved_logins.title":
      "디스크가 가득 찼습니다: 로그인 {count}건이 저장되지 않았습니다",
    "audit.accounts.unsaved_logins.meaning":
      "KohakuTerrarium이 멈출 때까지는 유효하지만, 그 뒤에는 다시 로그인해야 합니다. 공간을 비우면 자동으로 저장됩니다.",
    "audit.level.note": "참고용",
    "audit.level.chosen": "설정에 따른 상태",
    "audit.reach.page_refused.title": "거부함: {page} 사이트의 요청 ({count}건)",
    "audit.reach.page_refused.meaning":
      "KohakuTerrarium이 시작된 뒤 마지막으로 거부된 사이트입니다. 내 사이트라면 ‘휴대폰과 원격’에서 코드로 허용하세요.",
    "audit.reach.let_in.title": "KohakuTerrarium이 {name}에서 로그인 없이 응답합니다",
    "audit.reach.let_in.meaning":
      "이 주소를 허용했습니다. 내 프록시가 그곳에서 들여보낸 사람은 이 컴퓨터에서 명령을 실행할 수 있습니다.",
    "audit.reach.public_allowed.title":
      "인터넷과 다른 웹사이트에서 온 요청에 로그인 없이 응답합니다",
    "audit.reach.public_allowed.meaning":
      "‘내가 직접 보호함’이 선택되어 있습니다. 터널이나 프록시가 들여보낸 사람과 이 컴퓨터의 브라우저에 열린 웹사이트는 여기에서 명령을 실행할 수 있습니다.",
    "audit.reach.token_local.title": "이 컴퓨터에는 서버 토큰을 요구하지 않습니다",
    "audit.reach.token_local.meaning":
      "이 컴퓨터에서 온 요청에는 토큰 없이 응답하며, 여기 브라우저에 열린 웹사이트의 요청도 마찬가지입니다. 다른 컴퓨터에는 토큰이 필요합니다.",
    "audit.settings.unread.title": "KohakuTerrarium이 알 수 없는 값의 설정이 있습니다",
    "audit.settings.unread.meaning":
      "설정하지 않은 것으로 봅니다. 뒤에 있는 것이 쓸 수 있는 값입니다. KohakuTerrarium을 시작하는 곳이나 config.toml에서 고친 뒤 다시 시작하세요.",
    "audit.settings.login_kept.title":
      "config.toml을 읽을 수 없습니다: 로그인 설정은 이전 것을 계속 씁니다",
    "audit.settings.login_kept.meaning":
      "{fault}. 파일을 고친 뒤 KohakuTerrarium을 다시 시작하세요.",
    "audit.settings.login_unknown.title":
      "config.toml을 읽을 수 없습니다: KohakuTerrarium이 이 컴퓨터에만 응답합니다",
    "audit.settings.login_unknown.meaning":
      "{fault}. 누가 들어올 수 있는지는 이 파일에 적혀 있습니다. 고치면 다른 기기도 자동으로 다시 들어올 수 있습니다.",
    "audit.settings.damaged.title": "KohakuTerrarium이 다 읽지 못한 설정 파일",
    "audit.settings.damaged.meaning":
      "설정을 바꾸면 새 파일을 씁니다. 원래 내용은 아래 이름으로 남아 있습니다. 필요한 부분을 옮긴 뒤 남은 파일을 지우면 여기에 더 이상 나오지 않습니다.",
    "audit.accounts.open_registration.title":
      "페이지를 열 수 있는 사람은 누구나 계정을 만들 수 있습니다",
    "audit.accounts.open_registration.meaning":
      "가입이 열려 있습니다. 초대 링크를 쓰면 누가 들어올지 직접 정할 수 있습니다.",
    "audit.reach.machines.title": "내 네트워크의 주소로 다른 컴퓨터가 참여할 수 있습니다",
    "audit.reach.machines.meaning":
      "{address}에는 통행 코드가 있는 컴퓨터만 들어올 수 있습니다. 그러면 크리처가 대화와 필요한 모델 로그인을 가지고 그곳에서 실행될 수 있습니다. 지금 다른 컴퓨터에 있는 크리처: {creatures}. 꺼도 그곳에서 계속 실행됩니다.",
    "audit.reach.machines_afar.title": "페어링한 컴퓨터가 다른 네트워크에서 참여할 수 있습니다",
    "audit.reach.machines_afar.meaning":
      "{address}에는 여기서 허용된 키를 가진 컴퓨터만 들어올 수 있고, KT의 페이지는 그곳에 없습니다. 페어링됨: {machines}대. 생물은 대화와 필요한 모델 로그인을 가지고 그곳에서 실행될 수 있습니다.",
    "audit.lab.unencrypted.title": "암호화 없이 연결된 컴퓨터",
    "audit.lab.unencrypted.meaning":
      "중간 네트워크에 있는 다른 사람이 랩 토큰, 대화, 모델 로그인 정보 등 전송되는 내용을 읽을 수 있습니다. VPN 안에서는 문제가 되지 않습니다.",
    "audit.approvals.off.title": "새 세션에서는 크리처가 무언가를 바꾸기 전에 묻지 않습니다",
    "audit.approvals.off.meaning": "묻지 않고 파일을 바꾸고 명령을 실행합니다.",
    "audit.creatures.free.title": "실행 중이며 묻지 않고 변경하는 크리처",
    "audit.creatures.free.meaning": "묻지 않고 파일을 바꾸고 명령을 실행합니다.",
    "audit.approvals.remembered.title": "항상 허용한 도구",
    "audit.approvals.remembered.meaning": "이 세션들에서는 이 도구에 대해 더 이상 묻지 않습니다.",
    "audit.packages.full_access.title":
      "설치된 패키지는 KohakuTerrarium이 할 수 있는 모든 일을 할 수 있습니다",
    "audit.packages.full_access.meaning":
      "코드가 제한 없이 실행되며 키와 파일도 쓸 수 있습니다. 믿을 수 있는 것만 남겨 두세요.",
    "audit.packages.untried.title": "이 버전에서 시험하지 않은 패키지",
    "audit.packages.untried.meaning":
      "제작자가 이 KohakuTerrarium에서 아직 시험하지 않았습니다. 그래도 잘 작동할 수 있습니다. 문제가 있으면 업데이트가 있는지 확인하세요.",
    "audit.sandbox.commands.title": "이 컴퓨터에서는 샌드박스가 명령을 제한하지 못합니다",
    "audit.sandbox.commands.meaning":
      "명령을 가둘 수 있는 것은 macOS와 최신 Linux뿐입니다. 여기서는 파일과 웹 도구는 확인하지만 셸 명령이 하는 일은 확인하지 못합니다.",
    "audit.browser.own_servers.title": "KohakuTerrarium 자체를 열 수 있는 브라우저",
    "audit.browser.own_servers.meaning":
      "크리처가 방문한 웹 페이지가 KohakuTerrarium을 조작할 수 있습니다. 브라우저 플러그인 옵션에서 allow_host_api를 끄세요.",
  },
  de: {
    "audit.section": "Sicherheitscheck",
    "audit.desc":
      "Was dieses KohakuTerrarium offen lässt. Es wird nur angezeigt, nichts wird gesperrt.",
    "audit.noneForOthers": "Für andere ist nichts offen.",
    "audit.level.others": "Andere können das nutzen",
    "audit.level.owner": "Betrifft nur dich",
    "audit.more": "{n} weitere",
    "audit.brought": "kam mit KohakuTerrarium",
    "audit.silent": "{node} hat nicht geantwortet; darüber ist nichts bekannt.",
    "audit.coming": "{node} braucht lange zum Antworten; was dort offen ist, erscheint hier.",
    "audit.failed": "Die Liste konnte nicht gelesen werden.",
    "audit.fix.remote": "Einstellungen öffnen",
    "audit.fix.login": "Anmeldung einrichten",
    "audit.fix.machines_off": "Ausschalten",
    "audit.fix.machines": "Maschinen öffnen",
    "audit.fix.lab_guide": "Verschlüsselung einrichten",
    "audit.fix.invite_only": "Nur mit Einladung",
    "audit.fix.ask": "Vorher fragen",
    "audit.fix.library": "Liste öffnen",
    "audit.fix.session": "Sitzung öffnen",
    "audit.fix.forget": "Wieder fragen",
    "audit.fix.accounts": "Konten öffnen",
    "audit.fix.remove_device": "Entfernen",
    "audit.reach.no_login.title": "Andere Computer können KohakuTerrarium ohne Anmeldung öffnen",
    "audit.reach.no_login.meaning":
      "Es lauscht auf {address}. Wer diese Adresse erreicht, kann auf diesem Computer Befehle ausführen. Hat dieser Computer eine öffentliche IP-Adresse, sind das alle im Internet: Es reicht, die Adresse einzugeben.",
    "audit.reach.tunnel.title":
      "Ein Tunnel ist offen: Dieser Computer ist aus dem Internet erreichbar",
    "audit.reach.tunnel.meaning":
      "Unter {address} kommen nur gekoppelte Geräte herein (bisher {devices}). Jedes davon kann alles, was du hier kannst, auch das Terminal benutzen.",
    "audit.reach.agents.title": "Agenten von außen können diesen Computer benutzen",
    "audit.reach.agents.meaning":
      "Unter {address} kommen nur Agenten herein, die du erlaubt hast (bisher {agents}). Sie können auf diesem Computer Dateien ändern und Befehle ausführen.",
    "audit.reach.home.title":
      "Gekoppelte Geräte in deinem eigenen Netzwerk können diesen Computer benutzen",
    "audit.reach.home.meaning":
      "Unter {address} kommen nur gekoppelte Geräte herein (bisher {devices}). Jedes davon kann alles, was du hier kannst, auch das Terminal benutzen.",
    "audit.devices.unused.title": "Gekoppelte Geräte, die seit {days} Tagen niemand benutzt hat",
    "audit.devices.unused.meaning":
      "Sie kommen weiterhin herein. Das Datum ist die letzte Nutzung; entferne Geräte, die du nicht mehr hast.",
    "audit.accounts.full.title": ({ count }) =>
      `${Number(count) === 1 ? "1 Konto außer den Administratoren darf" : `${count} Konten außer den Administratoren dürfen`} hier alles`,
    "audit.accounts.full.meaning":
      "Sie können Befehle ausführen und praktisch alles auf diesem Computer lesen. Ein eingeschränktes Konto bekommt nur die Ordner, die du nennst.",
    "audit.accounts.unsaved_logins.title": ({ count }) =>
      `Der Datenträger ist voll: ${Number(count) === 1 ? "1 Anmeldung ist" : `${count} Anmeldungen sind`} nicht gespeichert`,
    "audit.accounts.unsaved_logins.meaning":
      "Sie gelten, bis KohakuTerrarium beendet wird; danach melden sich diese Personen neu an. Schaffe Platz, dann werden sie von selbst gespeichert.",
    "audit.level.note": "Nur zur Information",
    "audit.level.chosen": "Folgt aus deinen Einstellungen",
    "audit.reach.page_refused.title": "Abgelehnt: Anfragen der Website {page} ({count})",
    "audit.reach.page_refused.meaning":
      "Es ist die Website, die seit dem Start von KohakuTerrarium zuletzt abgelehnt wurde. Ist es deine, erlaube sie unter „Handy & Fernzugriff“ mit einem Code.",
    "audit.reach.let_in.title": "KohakuTerrarium antwortet unter {name} ohne Anmeldung",
    "audit.reach.let_in.meaning":
      "Du hast diese Adresse zugelassen. Wen dein eigener Proxy dort durchlässt, kann auf diesem Computer Befehle ausführen.",
    "audit.reach.public_allowed.title":
      "Anfragen aus dem Internet und von Websites werden ohne Anmeldung beantwortet",
    "audit.reach.public_allowed.meaning":
      "„Ich schütze es selbst“ ist gewählt. Wen dein Tunnel oder Proxy durchlässt, und eine Website, die in einem Browser auf diesem Computer offen ist, kann hier Befehle ausführen.",
    "audit.reach.token_local.title": "Dieser Computer wird nicht nach dem Server-Token gefragt",
    "audit.reach.token_local.meaning":
      "Anfragen von diesem Computer werden ohne Token beantwortet, auch die einer Website, die hier in einem Browser offen ist. Andere Computer brauchen das Token.",
    "audit.settings.unread.title": "Einstellungen mit einem Wert, den KohakuTerrarium nicht kennt",
    "audit.settings.unread.meaning":
      "Sie gelten als nicht gesetzt. Dahinter steht, was möglich ist: Berichtige sie dort, wo KohakuTerrarium gestartet wird, oder in config.toml, und starte es neu.",
    "audit.settings.login_kept.title":
      "config.toml ist nicht lesbar: Die bisherigen Login-Einstellungen gelten weiter",
    "audit.settings.login_kept.meaning":
      "{fault}. Berichtige die Datei und starte KohakuTerrarium neu.",
    "audit.settings.login_unknown.title":
      "config.toml ist nicht lesbar: KohakuTerrarium antwortet nur diesem Computer",
    "audit.settings.login_unknown.meaning":
      "{fault}. In der Datei steht, wer hereindarf. Sobald sie stimmt, kommen andere Geräte von selbst wieder hinein.",
    "audit.settings.damaged.title":
      "Einstellungsdateien, die KohakuTerrarium nicht ganz lesen konnte",
    "audit.settings.damaged.meaning":
      "Eine geänderte Einstellung beginnt eine neue Datei. Der alte Inhalt ist unter diesen Namen aufbewahrt: Übernimm daraus, was du brauchst, und lösche dann die aufbewahrte Datei, dann steht sie nicht mehr hier.",
    "audit.accounts.open_registration.title": "Wer die Seite öffnen kann, kann ein Konto anlegen",
    "audit.accounts.open_registration.meaning":
      "Die Registrierung ist offen. Mit einem Einladungslink entscheidest du, wer dazukommt.",
    "audit.reach.machines.title":
      "Andere Maschinen können unter einer Adresse in deinem Netzwerk beitreten",
    "audit.reach.machines.meaning":
      "Unter {address} kommt eine Maschine nur mit dem Zugangscode herein. Kreaturen können dann dort laufen, mit ihren Gesprächen und den Modell-Anmeldungen, die sie brauchen. Kreaturen auf anderen Maschinen jetzt: {creatures}; sie machen dort weiter, wenn du das ausschaltest.",
    "audit.reach.machines_afar.title": "Gekoppelte Computer können aus anderen Netzen beitreten",
    "audit.reach.machines_afar.meaning":
      "Unter {address} kommt ein Computer nur mit einem Schlüssel herein, den jemand hier erlaubt hat; die Seite von KT gibt es dort nicht. Gekoppelt: {machines}. Kreaturen können dort laufen, mit ihren Gesprächen und den Modell-Anmeldungen, die sie brauchen.",
    "audit.lab.unencrypted.title": "Ohne Verschlüsselung verbundene Maschinen",
    "audit.lab.unencrypted.meaning":
      "Andere im Netz dazwischen können mitlesen, was gesendet wird: das Token des Labors, Gespräche und Modell-Anmeldungen. In einem VPN spielt das keine Rolle.",
    "audit.approvals.off.title": "Neue Sitzungen fragen nicht, bevor Kreaturen etwas ändern",
    "audit.approvals.off.meaning":
      "Dateien werden geändert und Befehle ausgeführt, ohne dich zu fragen.",
    "audit.creatures.free.title": "Laufende Kreaturen, die ohne Rückfrage etwas ändern",
    "audit.creatures.free.meaning":
      "Sie ändern Dateien und führen Befehle aus, ohne dich zu fragen.",
    "audit.approvals.remembered.title": "Werkzeuge, die du immer erlaubst",
    "audit.approvals.remembered.meaning":
      "In diesen Sitzungen wird bei diesem Werkzeug nicht mehr nachgefragt.",
    "audit.packages.full_access.title":
      "Installierte Pakete können alles, was KohakuTerrarium kann",
    "audit.packages.full_access.meaning":
      "Ihr Code läuft ohne Grenzen, auch mit deinen Schlüsseln und Dateien. Behalte nur die, denen du vertraust.",
    "audit.packages.untried.title": "Pakete, die mit dieser Version nicht erprobt sind",
    "audit.packages.untried.meaning":
      "Ihre Autoren haben sie mit diesem KohakuTerrarium noch nicht erprobt. Vielleicht laufen sie trotzdem; wenn etwas nicht stimmt, suche zuerst nach einem Update.",
    "audit.sandbox.commands.title": "Die Sandbox hält auf diesem Computer keine Befehle zurück",
    "audit.sandbox.commands.meaning":
      "Nur macOS und neuere Linux-Versionen können einen Befehl einsperren. Hier prüft die Sandbox die Datei- und Webwerkzeuge, aber nicht, was ein Shell-Befehl tut.",
    "audit.browser.own_servers.title": "Browser, die KohakuTerrarium selbst öffnen dürfen",
    "audit.browser.own_servers.meaning":
      "Eine Webseite, die die Kreatur besucht, könnte dann KohakuTerrarium steuern. Schalte allow_host_api in den Optionen des Browser-Plugins aus.",
  },
}
