/** Settings, Machines: the switch that lets other machines join, and the command for one. */
export default {
  en: {
    "joining.title": "Let other machines join",
    "joining.hint":
      "Creatures on other computers show here and work together with the ones on this computer.",
    "joining.off": "Off",
    "joining.open": "Open at {address}",
    "joining.given":
      "KT was started with --mode lab-host: it is open until KT starts without that. The switch comes back then.",
    "joining.running": ({ creatures, machines }) =>
      creatures
        ? `${creatures} ${creatures === 1 ? "creature runs" : "creatures run"} on other machines now. If you switch this off, ${creatures === 1 ? "it goes" : "they go"} on there, and the machines show as away here.`
        : `${machines} ${machines === 1 ? "machine is" : "machines are"} connected, with no creature running there.`,
    "joining.place.home": "In my home network (recommended)",
    "joining.place.home.found": "KT finds the address by itself, now {address}.",
    "joining.place.home.none":
      "KT finds the address by itself. This computer is in no network now.",
    "joining.place.home.warn":
      "Not encrypted: people in the same network may be able to see the content.",
    "joining.place.here": "Only on this computer",
    "joining.place.here.hint":
      "For another KT on this computer, or behind your own proxy or tunnel.",
    "joining.more": "More",
    "joining.port": "Port",
    "joining.port.hint": "Another one, if a program already uses this one.",
    "joining.address": "Own address",
    "joining.address.hint":
      "Only if the one KT found does not fit: an IP address or the name of this computer, or the ws:// or wss:// address of your proxy or tunnel.",
    "joining.address.placeholder": "Found by KT",
    "joining.code": "Pass code",
    "joining.code.hint":
      "Whoever has it can join. A new one keeps out the old one; machines that are connected stay.",
    "joining.code.renew": "Make a new one",
    "joining.code.confirm":
      "Make a new pass code? Commands you copied before no longer work. Machines that are connected stay.",
    "joining.code.renewed": "New pass code made. Copy the command again.",
    "joining.reason.port_in_use":
      "Not open: another program uses port {port}. Close it, or choose another port under More.",
    "joining.reason.port_refused":
      "Not open: the system does not give port {port} to KT. Choose another one under More.",
    "joining.reason.address_not_here":
      "Not open: {own} is no address of this computer now. Change it under More, or leave it empty.",
    "joining.reason.no_network":
      "Not open: this computer is in no network. KT opens it by itself once there is one.",
    "joining.reason.failed":
      "Not open: {detail}. Choose another port or address under More; KT also tries again by itself.",
    "joining.reason.address_wrong":
      "That is no address. Use an IP address, a name, or an address that begins with ws:// or wss://.",
    "joining.reason.given_at_start":
      "KT was started with --mode lab-host, which decides until KT starts without it.",
    "joining.failed": "That did not work: {message}",
    "joining.add": "Add a machine",
    "joining.add.hint":
      "Copy one line and paste it into the terminal of that computer. The pass code is already in it. KT has to be installed there.",
    "joining.add.copy": "Copy command",
    "joining.add.more": "Name and start…",
    "joining.add.for": "Whose machine",
    "joining.add.for.hint":
      "It works for this account alone; the pass code in the command is theirs.",
    "joining.add.firewall":
      "Nothing happens there? The firewall of this computer may block port {port}.",
    "joining.none": "No other machine is here yet.",
    "joining.none.ask":
      "To bring a machine of your own in, ask an administrator of this KT for its command.",
    "joining.command.title": "Command for another machine",
    "joining.command.name": "Name of the machine",
    "joining.command.name.empty": "The name of that computer",
    "joining.command.install": "KT is not installed there yet?",
  },
  "zh-TW": {
    "joining.title": "讓別台電腦加入",
    "joining.hint": "其他電腦上的生物會出現在這裡，和這台的一起工作。",
    "joining.off": "關閉",
    "joining.open": "已開放：{address}",
    "joining.given":
      "KT 是用 --mode lab-host 啟動的，在不加這個選項重新啟動之前都會開著。到時開關會再出現。",
    "joining.running": ({ creatures, machines }) =>
      creatures
        ? `別台電腦上現在有 ${creatures} 隻生物。關掉後它們會在那邊繼續，那些電腦在這裡顯示為離線。`
        : `已連上 ${machines} 台電腦，上面沒有生物在跑。`,
    "joining.place.home": "在我家的網路裡（建議）",
    "joining.place.home.found": "KT 會自動尋找位址，現在是 {address}。",
    "joining.place.home.none": "KT 會自動尋找位址。這台電腦現在沒有連上任何網路。",
    "joining.place.home.warn": "沒有加密，同一個網路裡的人可能看得到內容。",
    "joining.place.here": "只有這台電腦",
    "joining.place.here.hint": "給這台電腦上的另一個 KT，或你自己的 proxy 和 tunnel 用。",
    "joining.more": "更多",
    "joining.port": "連接埠",
    "joining.port.hint": "已經有別的程式在用時，換一個。",
    "joining.address": "自己的位址",
    "joining.address.hint":
      "KT 找到的位址不合用時才需要：IP 位址、這台電腦的名稱，或你的 proxy 或 tunnel 的 ws://、wss:// 位址。",
    "joining.address.placeholder": "由 KT 自動尋找",
    "joining.code": "通行碼",
    "joining.code.hint": "有通行碼就能加入。換新的之後，舊的就不能用；已經連上的電腦不受影響。",
    "joining.code.renew": "換一個新的",
    "joining.code.confirm": "要換新的通行碼嗎？之前複製的指令會失效，已經連上的電腦不受影響。",
    "joining.code.renewed": "已換成新的通行碼。請重新複製指令。",
    "joining.reason.port_in_use":
      "沒有打開：別的程式正在用連接埠 {port}。關掉那個程式，或在「更多」裡換一個連接埠。",
    "joining.reason.port_refused":
      "沒有打開：系統不讓 KT 使用連接埠 {port}。請在「更多」裡換一個。",
    "joining.reason.address_not_here":
      "沒有打開：{own} 現在不是這台電腦的位址。請在「更多」裡修改，或留空。",
    "joining.reason.no_network": "沒有打開：這台電腦沒有連上網路。連上之後 KT 會自己打開。",
    "joining.reason.failed":
      "沒有打開：{detail}。請在「更多」裡換一個連接埠或位址；KT 也會自己再試。",
    "joining.reason.address_wrong":
      "這不是可用的位址。請填 IP 位址、名稱，或 ws://、wss:// 開頭的位址。",
    "joining.reason.given_at_start":
      "KT 是用 --mode lab-host 啟動的，在不加這個選項重新啟動之前由它決定。",
    "joining.failed": "沒有成功：{message}",
    "joining.add": "加一台電腦",
    "joining.add.hint":
      "複製一行指令，貼到那台電腦的終端機。通行碼已經在指令裡。那台電腦要先裝好 KT。",
    "joining.add.copy": "複製指令",
    "joining.add.more": "名稱與啟動…",
    "joining.add.for": "誰的電腦",
    "joining.add.for.hint": "它只替這個帳號工作；指令裡是這個帳號的通行碼。",
    "joining.add.firewall": "那邊一直連不上？這台電腦的防火牆可能擋住了連接埠 {port}。",
    "joining.none": "還沒有別台電腦。",
    "joining.none.ask": "想讓自己的電腦加入，請向這個 KT 的管理員要一行指令。",
    "joining.command.title": "給另一台電腦的指令",
    "joining.command.name": "電腦名稱",
    "joining.command.name.empty": "那台電腦的名稱",
    "joining.command.install": "那台電腦還沒有 KT？",
  },
  "zh-CN": {
    "joining.title": "让别的机器加入",
    "joining.hint": "其他电脑上的生物会出现在这里，和这台的一起工作。",
    "joining.off": "关闭",
    "joining.open": "已开放：{address}",
    "joining.given":
      "KT 是用 --mode lab-host 启动的，在不加这个选项重新启动之前都会开着。到时开关会再出现。",
    "joining.running": ({ creatures, machines }) =>
      creatures
        ? `别的机器上现在有 ${creatures} 只生物。关掉后它们会在那边继续，那些机器在这里显示为离线。`
        : `已连上 ${machines} 台机器，上面没有生物在运行。`,
    "joining.place.home": "在我家的网络里（推荐）",
    "joining.place.home.found": "KT 会自动查找地址，现在是 {address}。",
    "joining.place.home.none": "KT 会自动查找地址。这台电脑现在没有连上任何网络。",
    "joining.place.home.warn": "没有加密，同一个网络里的人可能看得到内容。",
    "joining.place.here": "只有这台电脑",
    "joining.place.here.hint": "给这台电脑上的另一个 KT，或你自己的反向代理和隧道用。",
    "joining.more": "更多",
    "joining.port": "端口",
    "joining.port.hint": "已经有别的程序在用时，换一个。",
    "joining.address": "自己的地址",
    "joining.address.hint":
      "KT 找到的地址不合用时才需要：IP 地址、这台电脑的名称，或你的代理或隧道的 ws://、wss:// 地址。",
    "joining.address.placeholder": "由 KT 自动查找",
    "joining.code": "通行码",
    "joining.code.hint": "有通行码就能加入。换新的之后，旧的就不能用；已经连上的机器不受影响。",
    "joining.code.renew": "换一个新的",
    "joining.code.confirm": "要换新的通行码吗？之前复制的命令会失效，已经连上的机器不受影响。",
    "joining.code.renewed": "已换成新的通行码。请重新复制命令。",
    "joining.reason.port_in_use":
      "没有打开：别的程序正在用端口 {port}。关掉那个程序，或在“更多”里换一个端口。",
    "joining.reason.port_refused": "没有打开：系统不让 KT 使用端口 {port}。请在“更多”里换一个。",
    "joining.reason.address_not_here":
      "没有打开：{own} 现在不是这台电脑的地址。请在“更多”里修改，或留空。",
    "joining.reason.no_network": "没有打开：这台电脑没有连上网络。连上之后 KT 会自己打开。",
    "joining.reason.failed": "没有打开：{detail}。请在“更多”里换一个端口或地址；KT 也会自己再试。",
    "joining.reason.address_wrong":
      "这不是可用的地址。请填 IP 地址、名称，或 ws://、wss:// 开头的地址。",
    "joining.reason.given_at_start":
      "KT 是用 --mode lab-host 启动的，在不加这个选项重新启动之前由它决定。",
    "joining.failed": "没有成功：{message}",
    "joining.add": "加一台机器",
    "joining.add.hint":
      "复制一行命令，粘贴到那台电脑的终端。通行码已经在命令里。那台电脑要先装好 KT。",
    "joining.add.copy": "复制命令",
    "joining.add.more": "名称与启动…",
    "joining.add.for": "谁的机器",
    "joining.add.for.hint": "它只为这个账号工作；命令里是这个账号的通行码。",
    "joining.add.firewall": "那边一直连不上？这台电脑的防火墙可能挡住了端口 {port}。",
    "joining.none": "还没有别的机器。",
    "joining.none.ask": "想让自己的机器加入，请向这个 KT 的管理员要一行命令。",
    "joining.command.title": "给另一台机器的命令",
    "joining.command.name": "机器名称",
    "joining.command.name.empty": "那台电脑的名称",
    "joining.command.install": "那台电脑还没有 KT？",
  },
  ja: {
    "joining.title": "ほかのマシンの参加を許可",
    "joining.hint":
      "ほかのコンピューターのクリーチャーがここに表示され、このコンピューターのものと一緒に働きます。",
    "joining.off": "オフ",
    "joining.open": "{address} で受け付け中",
    "joining.given":
      "KT は --mode lab-host で起動されました。これを付けずに起動し直すまで開いたままです。その後はスイッチが表示されます。",
    "joining.running": ({ creatures, machines }) =>
      creatures
        ? `今、ほかのマシンに ${creatures} 体のクリーチャーがいます。オフにしてもそこで動き続け、マシンはここでは未接続と表示されます。`
        : `${machines} 台のマシンが接続中です。そこで動いているクリーチャーはいません。`,
    "joining.place.home": "自宅のネットワーク内（おすすめ）",
    "joining.place.home.found": "アドレスは KT が見つけます。今は {address} です。",
    "joining.place.home.none":
      "アドレスは KT が見つけます。このコンピューターは今、どのネットワークにもつながっていません。",
    "joining.place.home.warn":
      "暗号化されません。同じネットワークにいる人に内容が見える可能性があります。",
    "joining.place.here": "このコンピューターだけ",
    "joining.place.here.hint":
      "このコンピューターの別の KT や、自分のプロキシ、トンネルの後ろで使う場合に。",
    "joining.more": "その他",
    "joining.port": "ポート",
    "joining.port.hint": "ほかのプログラムが使っている場合は別の番号に。",
    "joining.address": "自分で決めるアドレス",
    "joining.address.hint":
      "KT が見つけたアドレスが合わないときだけ：IP アドレス、このコンピューターの名前、またはプロキシやトンネルの ws://、wss:// アドレス。",
    "joining.address.placeholder": "KT が見つけます",
    "joining.code": "パスコード",
    "joining.code.hint":
      "これがあれば参加できます。新しくすると古いものは使えなくなります。接続中のマシンはそのままです。",
    "joining.code.renew": "新しくする",
    "joining.code.confirm":
      "パスコードを新しくしますか？前にコピーしたコマンドは使えなくなります。接続中のマシンはそのままです。",
    "joining.code.renewed": "パスコードを新しくしました。コマンドをコピーし直してください。",
    "joining.reason.port_in_use":
      "開いていません：ほかのプログラムがポート {port} を使っています。そのプログラムを閉じるか、「その他」で別のポートにしてください。",
    "joining.reason.port_refused":
      "開いていません：システムがポート {port} を KT に使わせません。「その他」で別のポートにしてください。",
    "joining.reason.address_not_here":
      "開いていません：{own} は今、このコンピューターのアドレスではありません。「その他」で直すか、空にしてください。",
    "joining.reason.no_network":
      "開いていません：このコンピューターはネットワークにつながっていません。つながると KT が自動で開きます。",
    "joining.reason.failed":
      "開いていません：{detail}。「その他」で別のポートかアドレスにしてください。KT も自動で再試行します。",
    "joining.reason.address_wrong":
      "これはアドレスとして使えません。IP アドレス、名前、または ws:// か wss:// で始まるアドレスを入力してください。",
    "joining.reason.given_at_start":
      "KT は --mode lab-host で起動されました。これを付けずに起動し直すまで、その設定が使われます。",
    "joining.failed": "できませんでした：{message}",
    "joining.add": "マシンを追加",
    "joining.add.hint":
      "1 行コピーして、そのコンピューターのターミナルに貼り付けます。パスコードはもう入っています。そこに KT がインストールされている必要があります。",
    "joining.add.copy": "コマンドをコピー",
    "joining.add.more": "名前と起動…",
    "joining.add.for": "誰のマシンか",
    "joining.add.for.hint":
      "このアカウント専用です。コマンドにはそのアカウントのパスコードが入っています。",
    "joining.add.firewall":
      "接続できませんか？このコンピューターのファイアウォールがポート {port} を止めているかもしれません。",
    "joining.none": "ほかのマシンはまだありません。",
    "joining.none.ask": "自分のマシンを加えるには、この KT の管理者にコマンドをもらってください。",
    "joining.command.title": "ほかのマシン用のコマンド",
    "joining.command.name": "マシンの名前",
    "joining.command.name.empty": "そのコンピューターの名前",
    "joining.command.install": "そのコンピューターにまだ KT がありませんか？",
  },
  ko: {
    "joining.title": "다른 컴퓨터의 참여 허용",
    "joining.hint": "다른 컴퓨터의 크리처가 여기에 나타나 이 컴퓨터의 크리처와 함께 일합니다.",
    "joining.off": "꺼짐",
    "joining.open": "{address}에서 열려 있음",
    "joining.given":
      "KT가 --mode lab-host로 시작되었습니다. 이 옵션 없이 다시 시작할 때까지 열려 있으며, 그때 스위치가 다시 나타납니다.",
    "joining.running": ({ creatures, machines }) =>
      creatures
        ? `지금 다른 컴퓨터에 크리처 ${creatures}마리가 있습니다. 끄면 그곳에서 계속 실행되고, 그 컴퓨터는 여기에서 연결 끊김으로 표시됩니다.`
        : `컴퓨터 ${machines}대가 연결되어 있고, 그곳에서 실행 중인 크리처는 없습니다.`,
    "joining.place.home": "집 네트워크 안에서(권장)",
    "joining.place.home.found": "주소는 KT가 찾습니다. 지금은 {address}입니다.",
    "joining.place.home.none":
      "주소는 KT가 찾습니다. 이 컴퓨터는 지금 네트워크에 연결되어 있지 않습니다.",
    "joining.place.home.warn":
      "암호화되지 않습니다. 같은 네트워크에 있는 사람이 내용을 볼 수도 있습니다.",
    "joining.place.here": "이 컴퓨터에서만",
    "joining.place.here.hint":
      "이 컴퓨터의 다른 KT나, 직접 만든 프록시 또는 터널 뒤에서 쓸 때 고르세요.",
    "joining.more": "더 보기",
    "joining.port": "포트",
    "joining.port.hint": "다른 프로그램이 이미 쓰고 있으면 바꾸세요.",
    "joining.address": "직접 정한 주소",
    "joining.address.hint":
      "KT가 찾은 주소가 맞지 않을 때만 필요합니다. IP 주소, 이 컴퓨터의 이름, 또는 프록시나 터널의 ws://, wss:// 주소를 넣으세요.",
    "joining.address.placeholder": "KT가 찾음",
    "joining.code": "통행 코드",
    "joining.code.hint":
      "이 코드가 있으면 참여할 수 있습니다. 새로 만들면 예전 코드는 쓸 수 없고, 연결된 컴퓨터는 그대로 있습니다.",
    "joining.code.renew": "새로 만들기",
    "joining.code.confirm":
      "통행 코드를 새로 만들까요? 전에 복사한 명령은 쓸 수 없게 됩니다. 연결된 컴퓨터는 그대로 있습니다.",
    "joining.code.renewed": "새 통행 코드를 만들었습니다. 명령을 다시 복사하세요.",
    "joining.reason.port_in_use":
      "열리지 않음: 다른 프로그램이 {port} 포트를 쓰고 있습니다. 그 프로그램을 닫거나 ‘더 보기’에서 다른 포트를 고르세요.",
    "joining.reason.port_refused":
      "열리지 않음: 시스템이 {port} 포트를 KT에 내주지 않습니다. ‘더 보기’에서 다른 포트를 고르세요.",
    "joining.reason.address_not_here":
      "열리지 않음: {own}은(는) 지금 이 컴퓨터의 주소가 아닙니다. ‘더 보기’에서 바꾸거나 비워 두세요.",
    "joining.reason.no_network":
      "열리지 않음: 이 컴퓨터가 네트워크에 연결되어 있지 않습니다. 연결되면 KT가 스스로 엽니다.",
    "joining.reason.failed":
      "열리지 않음: {detail}. ‘더 보기’에서 다른 포트나 주소를 고르세요. KT도 스스로 다시 시도합니다.",
    "joining.reason.address_wrong":
      "쓸 수 없는 주소입니다. IP 주소, 이름, 또는 ws://나 wss://로 시작하는 주소를 넣으세요.",
    "joining.reason.given_at_start":
      "KT가 --mode lab-host로 시작되었습니다. 이 옵션 없이 다시 시작할 때까지 그 설정을 따릅니다.",
    "joining.failed": "실패했습니다: {message}",
    "joining.add": "컴퓨터 추가",
    "joining.add.hint":
      "한 줄을 복사해 그 컴퓨터의 터미널에 붙여 넣으세요. 통행 코드는 이미 들어 있습니다. 그 컴퓨터에 KT가 설치되어 있어야 합니다.",
    "joining.add.copy": "명령 복사",
    "joining.add.more": "이름과 시작…",
    "joining.add.for": "누구의 컴퓨터인가",
    "joining.add.for.hint":
      "이 계정에서만 쓸 수 있습니다. 명령에는 그 계정의 통행 코드가 들어 있습니다.",
    "joining.add.firewall":
      "연결되지 않나요? 이 컴퓨터의 방화벽이 {port} 포트를 막고 있을 수 있습니다.",
    "joining.none": "아직 다른 컴퓨터가 없습니다.",
    "joining.none.ask": "내 컴퓨터를 연결하려면 이 KT의 관리자에게 명령을 요청하세요.",
    "joining.command.title": "다른 컴퓨터용 명령",
    "joining.command.name": "컴퓨터 이름",
    "joining.command.name.empty": "그 컴퓨터의 이름",
    "joining.command.install": "그 컴퓨터에 아직 KT가 없나요?",
  },
  de: {
    "joining.title": "Andere Maschinen beitreten lassen",
    "joining.hint":
      "Kreaturen auf anderen Computern erscheinen hier und arbeiten mit denen auf diesem Computer zusammen.",
    "joining.off": "Aus",
    "joining.open": "Offen unter {address}",
    "joining.given":
      "KT wurde mit --mode lab-host gestartet und ist offen, bis KT ohne diese Option startet. Dann gibt es den Schalter wieder.",
    "joining.running": ({ creatures, machines }) =>
      creatures
        ? `Auf anderen Maschinen ${creatures === 1 ? "läuft gerade 1 Kreatur" : `laufen gerade ${creatures} Kreaturen`}. Schaltest du aus, ${creatures === 1 ? "macht sie" : "machen sie"} dort weiter, und die Maschinen gelten hier als getrennt.`
        : `${machines} ${machines === 1 ? "Maschine ist" : "Maschinen sind"} verbunden, dort läuft keine Kreatur.`,
    "joining.place.home": "In meinem Heimnetz (empfohlen)",
    "joining.place.home.found": "KT findet die Adresse selbst, gerade {address}.",
    "joining.place.home.none":
      "KT findet die Adresse selbst. Dieser Computer ist gerade in keinem Netz.",
    "joining.place.home.warn":
      "Nicht verschlüsselt: Leute im selben Netz können den Inhalt vielleicht sehen.",
    "joining.place.here": "Nur auf diesem Computer",
    "joining.place.here.hint":
      "Für ein weiteres KT auf diesem Computer oder hinter deinem eigenen Proxy oder Tunnel.",
    "joining.more": "Mehr",
    "joining.port": "Port",
    "joining.port.hint": "Ein anderer, falls schon ein Programm diesen benutzt.",
    "joining.address": "Eigene Adresse",
    "joining.address.hint":
      "Nur wenn die gefundene nicht passt: eine IP-Adresse, der Name dieses Computers oder die ws://- oder wss://-Adresse deines Proxys oder Tunnels.",
    "joining.address.placeholder": "Findet KT",
    "joining.code": "Zugangscode",
    "joining.code.hint":
      "Wer ihn hat, kann beitreten. Mit einem neuen gilt der alte nicht mehr; verbundene Maschinen bleiben.",
    "joining.code.renew": "Neuen erstellen",
    "joining.code.confirm":
      "Einen neuen Zugangscode erstellen? Früher kopierte Befehle funktionieren dann nicht mehr. Verbundene Maschinen bleiben.",
    "joining.code.renewed": "Neuer Zugangscode erstellt. Kopiere den Befehl noch einmal.",
    "joining.reason.port_in_use":
      "Nicht offen: Ein anderes Programm benutzt Port {port}. Schließe es oder wähle unter „Mehr“ einen anderen Port.",
    "joining.reason.port_refused":
      "Nicht offen: Das System gibt KT den Port {port} nicht. Wähle unter „Mehr“ einen anderen.",
    "joining.reason.address_not_here":
      "Nicht offen: {own} ist gerade keine Adresse dieses Computers. Ändere sie unter „Mehr“ oder lass sie leer.",
    "joining.reason.no_network":
      "Nicht offen: Dieser Computer ist in keinem Netz. KT öffnet den Zugang von selbst, sobald es eins gibt.",
    "joining.reason.failed":
      "Nicht offen: {detail}. Wähle unter „Mehr“ einen anderen Port oder eine andere Adresse; KT versucht es auch selbst wieder.",
    "joining.reason.address_wrong":
      "Das ist keine Adresse. Nimm eine IP-Adresse, einen Namen oder eine Adresse, die mit ws:// oder wss:// beginnt.",
    "joining.reason.given_at_start":
      "KT wurde mit --mode lab-host gestartet; das gilt, bis KT ohne diese Option startet.",
    "joining.failed": "Das hat nicht geklappt: {message}",
    "joining.add": "Eine Maschine hinzufügen",
    "joining.add.hint":
      "Kopiere eine Zeile und füge sie im Terminal des anderen Computers ein. Der Zugangscode steht schon darin. KT muss dort installiert sein.",
    "joining.add.copy": "Befehl kopieren",
    "joining.add.more": "Name und Start…",
    "joining.add.for": "Wessen Maschine",
    "joining.add.for.hint":
      "Sie arbeitet nur für dieses Konto; im Befehl steht dessen Zugangscode.",
    "joining.add.firewall":
      "Dort passiert nichts? Vielleicht sperrt die Firewall dieses Computers Port {port}.",
    "joining.none": "Noch keine andere Maschine.",
    "joining.none.ask":
      "Um eine eigene Maschine hinzuzufügen, frage einen Administrator dieses KT nach dem Befehl.",
    "joining.command.title": "Befehl für eine andere Maschine",
    "joining.command.name": "Name der Maschine",
    "joining.command.name.empty": "Der Name des anderen Computers",
    "joining.command.install": "Ist KT dort noch nicht installiert?",
  },
}
