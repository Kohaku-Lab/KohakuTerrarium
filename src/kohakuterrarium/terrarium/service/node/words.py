"""What a user is told when a machine gave no answer, and its translations.

``OWN`` is the node process of this computer. The translations are in the order of
the other tables: zh-TW, zh-CN, ja, ko, de.
"""

from kohakuterrarium.builtins.command_words import away

OWN_START_CUT = (
    "The process that runs the creatures ended while this session was starting. "
    "KohakuTerrarium starts that process again by itself. If the session did start, "
    "it appears in the list."
)
OWN_ADD_CUT = (
    "The process that runs the creatures ended while this creature was being added. "
    "KohakuTerrarium starts that process again by itself. If the creature was added, "
    "it appears in the session."
)
OWN_LOST = (
    "The process that runs the creatures ended before it answered. KohakuTerrarium "
    "starts it again by itself. If nothing has changed then, try again."
)
OWN_SLOW = (
    "The process that runs the creatures takes long to answer. This may still be "
    "done; if it is not, try again later."
)
OWN_STARTING = (
    "The process that runs the creatures is still starting. Nothing was done; try "
    "again in a moment."
)
START_CUT = (
    "The connection to {machine} broke while this session was starting. If it did "
    "start, it appears in the list when {machine} is back."
)
ADD_CUT = (
    "The connection to {machine} broke while this creature was being added. If it "
    "was added, it appears in the session when {machine} is back."
)
START_SLOW = (
    "{machine} takes long to start this session. It may still start; it appears in "
    "the list if it does."
)
ADD_SLOW = (
    "{machine} takes long to add this creature. It may still be added; it appears in "
    "the session if it is."
)
LOST = (
    "The connection to {machine} broke before it answered. If nothing has changed "
    "when {machine} is back, try again."
)
SLOW = (
    "{machine} takes long to answer. This may still be done; if it is not, try again "
    "later."
)

WORDS = {
    **away.WORDS,
    OWN_START_CUT: (
        "工作階段啟動途中，執行生物的程序結束了。KohakuTerrarium 會自己重新啟動它。如果工作階段已經啟動，就會出現在清單裡。",
        "会话启动途中，运行生物的进程结束了。KohakuTerrarium 会自己重新启动它。如果会话已经启动，就会出现在列表里。",
        "セッションの開始中に、クリーチャーを動かすプロセスが終了しました。KohakuTerrarium が自動で起動し直します。セッションが開始できていれば、一覧に表示されます。",
        "세션을 시작하는 중에 크리처를 실행하는 프로세스가 종료되었습니다. KohakuTerrarium이 자동으로 다시 시작합니다. 세션이 시작되었다면 목록에 나타납니다.",
        "Der Prozess, in dem die Kreaturen laufen, endete, während diese Sitzung startete. KohakuTerrarium startet ihn von selbst neu. Falls die Sitzung gestartet ist, erscheint sie in der Liste.",
    ),
    OWN_ADD_CUT: (
        "加入生物途中，執行生物的程序結束了。KohakuTerrarium 會自己重新啟動它。如果生物已經加入，就會出現在工作階段裡。",
        "添加生物途中，运行生物的进程结束了。KohakuTerrarium 会自己重新启动它。如果生物已经添加，就会出现在会话里。",
        "クリーチャーの追加中に、クリーチャーを動かすプロセスが終了しました。KohakuTerrarium が自動で起動し直します。追加できていれば、セッションに表示されます。",
        "크리처를 추가하는 중에 크리처를 실행하는 프로세스가 종료되었습니다. KohakuTerrarium이 자동으로 다시 시작합니다. 크리처가 추가되었다면 세션에 나타납니다.",
        "Der Prozess, in dem die Kreaturen laufen, endete, während diese Kreatur hinzugefügt wurde. KohakuTerrarium startet ihn von selbst neu. Falls die Kreatur hinzugefügt ist, erscheint sie in der Sitzung.",
    ),
    OWN_LOST: (
        "執行生物的程序還沒回應就結束了。KohakuTerrarium 會自己重新啟動它。如果之後沒有任何改變，請再試一次。",
        "运行生物的进程还没回应就结束了。KohakuTerrarium 会自己重新启动它。如果之后没有任何改变，请再试一次。",
        "クリーチャーを動かすプロセスが応答する前に終了しました。KohakuTerrarium が自動で起動し直します。そのあとも何も変わっていなければ、もう一度試してください。",
        "크리처를 실행하는 프로세스가 응답하기 전에 종료되었습니다. KohakuTerrarium이 자동으로 다시 시작합니다. 그 뒤에도 바뀐 것이 없으면 다시 시도하세요.",
        "Der Prozess, in dem die Kreaturen laufen, endete, bevor er geantwortet hat. KohakuTerrarium startet ihn von selbst neu. Falls sich dann nichts geändert hat, versuche es noch einmal.",
    ),
    OWN_SLOW: (
        "執行生物的程序很久沒有回應。這件事可能還會完成；如果沒有，請晚點再試。",
        "运行生物的进程很久没有回应。这件事可能还会完成；如果没有，请晚点再试。",
        "クリーチャーを動かすプロセスの応答に時間がかかっています。まだ実行される可能性があります。されなければ、あとでもう一度試してください。",
        "크리처를 실행하는 프로세스의 응답이 오래 걸립니다. 아직 처리될 수 있습니다. 처리되지 않으면 나중에 다시 시도하세요.",
        "Der Prozess, in dem die Kreaturen laufen, braucht lange für eine Antwort. Vielleicht wird das noch erledigt; falls nicht, versuche es später noch einmal.",
    ),
    OWN_STARTING: (
        "執行生物的程序還在啟動。什麼都還沒做，請稍後再試。",
        "运行生物的进程还在启动。什么都还没做，请稍后再试。",
        "クリーチャーを動かすプロセスはまだ起動中です。何も行われていません。少し待ってからもう一度試してください。",
        "크리처를 실행하는 프로세스가 아직 시작되는 중입니다. 아무것도 처리되지 않았습니다. 잠시 후 다시 시도하세요.",
        "Der Prozess, in dem die Kreaturen laufen, startet noch. Es wurde nichts getan; versuche es gleich noch einmal.",
    ),
    START_CUT: (
        "工作階段啟動途中，與 {machine} 的連線中斷了。如果已經啟動，{machine} 回來後它就會出現在清單裡。",
        "会话启动途中，与 {machine} 的连接断开了。如果已经启动，{machine} 回来后它就会出现在列表里。",
        "セッションの開始中に {machine} との接続が切れました。開始できていれば、{machine} が戻ったときに一覧に表示されます。",
        "세션을 시작하는 중에 {machine}과(와)의 연결이 끊어졌습니다. 시작되었다면 {machine}이(가) 돌아왔을 때 목록에 나타납니다.",
        "Die Verbindung zu {machine} brach ab, während diese Sitzung startete. Falls sie gestartet ist, erscheint sie in der Liste, sobald {machine} wieder da ist.",
    ),
    ADD_CUT: (
        "加入生物途中，與 {machine} 的連線中斷了。如果已經加入，{machine} 回來後它就會出現在工作階段裡。",
        "添加生物途中，与 {machine} 的连接断开了。如果已经添加，{machine} 回来后它就会出现在会话里。",
        "クリーチャーの追加中に {machine} との接続が切れました。追加できていれば、{machine} が戻ったときにセッションに表示されます。",
        "크리처를 추가하는 중에 {machine}과(와)의 연결이 끊어졌습니다. 추가되었다면 {machine}이(가) 돌아왔을 때 세션에 나타납니다.",
        "Die Verbindung zu {machine} brach ab, während diese Kreatur hinzugefügt wurde. Falls sie hinzugefügt ist, erscheint sie in der Sitzung, sobald {machine} wieder da ist.",
    ),
    START_SLOW: (
        "{machine} 啟動這個工作階段花了很久。它可能還會啟動；啟動後就會出現在清單裡。",
        "{machine} 启动这个会话花了很久。它可能还会启动；启动后就会出现在列表里。",
        "{machine} でのセッションの開始に時間がかかっています。まだ開始される可能性があり、開始されれば一覧に表示されます。",
        "{machine}에서 이 세션을 시작하는 데 오래 걸립니다. 아직 시작될 수 있으며, 시작되면 목록에 나타납니다.",
        "{machine} braucht lange, um diese Sitzung zu starten. Sie kann noch starten; dann erscheint sie in der Liste.",
    ),
    ADD_SLOW: (
        "{machine} 加入這隻生物花了很久。它可能還會加入；加入後就會出現在工作階段裡。",
        "{machine} 添加这只生物花了很久。它可能还会添加；添加后就会出现在会话里。",
        "{machine} でのクリーチャーの追加に時間がかかっています。まだ追加される可能性があり、追加されればセッションに表示されます。",
        "{machine}에서 이 크리처를 추가하는 데 오래 걸립니다. 아직 추가될 수 있으며, 추가되면 세션에 나타납니다.",
        "{machine} braucht lange, um diese Kreatur hinzuzufügen. Sie kann noch hinzukommen; dann erscheint sie in der Sitzung.",
    ),
    LOST: (
        "{machine} 還沒回應，連線就中斷了。如果 {machine} 回來後沒有任何改變，請再試一次。",
        "{machine} 还没回应，连接就断开了。如果 {machine} 回来后没有任何改变，请再试一次。",
        "{machine} が応答する前に接続が切れました。{machine} が戻っても何も変わっていなければ、もう一度試してください。",
        "{machine}이(가) 응답하기 전에 연결이 끊어졌습니다. {machine}이(가) 돌아온 뒤에도 바뀐 것이 없으면 다시 시도하세요.",
        "Die Verbindung zu {machine} brach ab, bevor eine Antwort kam. Falls sich nichts geändert hat, wenn {machine} wieder da ist, versuche es noch einmal.",
    ),
    SLOW: (
        "{machine} 很久沒有回應。這件事可能還會完成；如果沒有，請晚點再試。",
        "{machine} 很久没有回应。这件事可能还会完成；如果没有，请晚点再试。",
        "{machine} の応答に時間がかかっています。まだ実行される可能性があります。されなければ、あとでもう一度試してください。",
        "{machine}의 응답이 오래 걸립니다. 아직 처리될 수 있습니다. 처리되지 않으면 나중에 다시 시도하세요.",
        "{machine} braucht lange für eine Antwort. Vielleicht wird das noch erledigt; falls nicht, versuche es später noch einmal.",
    ),
}

__all__ = [
    "ADD_CUT",
    "ADD_SLOW",
    "LOST",
    "OWN_ADD_CUT",
    "OWN_LOST",
    "OWN_SLOW",
    "OWN_STARTING",
    "OWN_START_CUT",
    "SLOW",
    "START_CUT",
    "START_SLOW",
    "WORDS",
]
