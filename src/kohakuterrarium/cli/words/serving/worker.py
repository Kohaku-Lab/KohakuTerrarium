"""Why a worker is not connected to its host."""

WORDS: dict[str, tuple[str, ...]] = {
    "could not connect to {address}: {why}": (
        "連不上 {address}：{why}",
        "连不上 {address}：{why}",
        "{address} につながりません：{why}",
        "{address}에 연결할 수 없습니다: {why}",
        "Keine Verbindung zu {address}: {why}",
    ),
    "did not receive a valid HTTP response": (
        "那裡沒有主機回應",
        "那里没有主机回应",
        "そこでホストが応答していません",
        "그곳에서 호스트가 응답하지 않습니다",
        "Dort antwortet kein Host",
    ),
    "the host does not take this pass code: copy the line in Settings, Machines again": (
        "主機不接受這個通行碼：請到「設定」>「電腦」重新複製指令",
        "主机不接受这个通行码：请到“设置”>“机器”重新复制命令",
        "ホストがこのパスコードを受け付けません。「設定」>「マシン」でコマンドをもう一度コピーしてください",
        "호스트가 이 통행 코드를 받지 않습니다. 설정 > 컴퓨터에서 명령을 다시 복사하세요",
        "Der Host nimmt diesen Zugangscode nicht an: Kopiere die Zeile unter Einstellungen > Maschinen noch einmal",
    ),
    "this machine is blocked on the host; it can be unblocked in Settings, Machines": (
        "主機封鎖了這台電腦；可以到主機的「設定」>「電腦」解除封鎖",
        "主机封禁了这台机器；可以到主机的“设置”>“机器”解除封禁",
        "このマシンはホストでブロックされています。ホストの「設定」>「マシン」で解除できます",
        "이 컴퓨터는 호스트에서 차단되었습니다. 호스트의 설정 > 컴퓨터에서 풀 수 있습니다",
        "Diese Maschine ist auf dem Host gesperrt; dort lässt sie sich unter Einstellungen > Maschinen entsperren",
    ),
    "another machine is connected under this name: choose one with --name": (
        "已經有另一台電腦用這個名稱連線：請用 --name 換一個",
        "已经有另一台电脑用这个名称连接：请用 --name 换一个",
        "この名前では別のマシンがつながっています。--name で別の名前にしてください",
        "이 이름으로 다른 컴퓨터가 연결되어 있습니다. --name으로 다른 이름을 고르세요",
        "Unter diesem Namen ist schon ein anderer Computer verbunden: Wähle mit --name einen anderen",
    ),
    "the host is older than this machine: update KohakuTerrarium on the host with `kt self-update`, start it again, and then this worker ({versions})": (
        "主機的 KohakuTerrarium 比這台電腦的舊：請在主機執行 `kt self-update` 更新並重新啟動，再重新啟動這個 worker（{versions}）",
        "主机的 KohakuTerrarium 比这台电脑的旧：请在主机执行 `kt self-update` 更新并重新启动，再重新启动这个 worker（{versions}）",
        "ホストの KohakuTerrarium がこのマシンより古いです。ホストで `kt self-update` を実行して起動し直し、そのあとこの worker を起動し直してください（{versions}）",
        "호스트의 KohakuTerrarium이 이 컴퓨터보다 오래되었습니다. 호스트에서 `kt self-update`로 업데이트하고 다시 시작한 뒤 이 worker를 다시 시작하세요({versions})",
        "Der Host ist älter als dieser Computer: Aktualisiere KohakuTerrarium dort mit `kt self-update`, starte es neu und dann diesen Worker ({versions})",
    ),
}
