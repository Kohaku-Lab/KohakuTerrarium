---
title: 有期限的關閉
summary: Agent.stop 如何用一個共用期限限制呼叫方的等待、讓一般取消保持冪等，並如實回報被強制或被放棄的工作。
tags:
  - concepts
  - impl-notes
  - lifecycle
---

# 有期限的關閉

## 這要解決的問題

一般取消是冪等的：一次中斷送出一個 `Task.cancel()`，之後的 `stop()` 會併入那個請求，而不會再次打斷清理。這保護了工具歷史，但工具或清理的 coroutine 可能壓下取消，或永遠等待，沒有期限的 `stop()` 就永遠不會返回。再送一次 `cancel()` 不是出路：它可能弄丟結果、打斷資源釋放，而且仍然停不下不合作的工作。

## 考慮過的方案

- **一律取消兩次。** 不採用：它悄悄把「請停止」變成「強制停止」，並丟掉已結清的結果。
- **每個階段都包一層 `asyncio.wait_for()`。** 不採用：`wait_for` 取消內層的 awaitable 之後，會等那個取消結束，所以可能超過自己的期限。每階段各自的逾時加起來，總時間也沒有上限。
- **一個共用期限，加上明確的升級（採用）。**

## 我們怎麼做

`await agent.stop(grace=None, force=False)` 回傳一份 `ShutdownReport`。

- **沒有 `grace`：** 無限期等待合作式的結清。這是預設。清理階段直接在原處等待，所以進行中的回合在被取消之前不會再往前走。
- **`grace=<秒數>`：** 設定一個單調時鐘的期限，由所有階段共用（外掛、處理中的 task、回合鎖、消費者、MCP、工具 job、子代理、中斷的收尾函式、觸發器、輸入、壓縮、輸出、provider）。後來的請求可以把它提前，但不會重設或延後。等待使用 `asyncio.wait(timeout=...)`，到期就返回，不取消任何東西。
- **期限到了：** 未結清的工作是被*放棄*，而不是再取消一次。後面的每個清理階段仍會開始，讓資源可以釋放，但不等待它們。呼叫會拋出帶著報告的 `ShutdownIncompleteError`（一種 `TimeoutError`）。
- **`force=True`：** 明確、具破壞性的升級。期限到時仍在執行的工作（不含清理階段）會再收到一次 `cancel()`，並多得一段時間（`FORCE_SETTLE_SECONDS`，1 秒）。`force` 需要有期限。強制關閉永遠不會回報為已結清，即使每個 task 都已結束。
- **重複或同時的呼叫**會併入進行中的關閉。一般的重複呼叫不會升級。第二個呼叫方的 `stop(grace=g)` 會為沒有期限的進行中關閉加上期限。關閉不完整之後的 `stop(force=True)` 會對被放棄的工作升級。

### 報告欄位

| 欄位 | 含義 |
|-------|---------|
| `settled` | 每個追蹤中的 task 都經由一般的合作式取消結束。 |
| `terminated` | 每個追蹤中的 task 都已結束，不論怎麼結束的。 |
| `timed_out` / `expired_stage` | 期限已過，以及在哪個階段。 |
| `forced` | 使用了升級的取消。 |
| `abandoned` | 關閉不再等待的項目標籤（`processing`、`job:<id>`、`subagent:<id>`、`finalizer:<name>`、`stage:<name>`）。 |
| `errors` | 結清與關閉 provider 時的失敗。 |

`settled=False, terminated=True` 表示強制關閉已完成。`terminated=False` 表示呼叫已返回，但工作可能還在執行。在期限內返回不代表工作已經結束。

### 遲來的寫入

期限第一次到期時，agent 在返回之前撤銷它的出口：`OutputRouter.revoke()` 丟棄之後的事件（也涵蓋作為路由器次要輸出的工作階段輸出），`Conversation.seal()` 讓每次改動都拋出 `ConversationSealedError`。被放棄的工作之後才完成時，不能改變歷史或輸出。它的失敗會寫入日誌。

被放棄的工作還活著時，`start()` 拒絕重新啟動（`ConflictError`）。全部結束之後，`start()` 會重新打開這些出口。

### 錯誤的優先順序

1. 只要有工作被強制或放棄，就是 `ShutdownIncompleteError`；第一個結清或 provider 錯誤是它的 `__cause__`。
2. 否則是被中斷 job 的結清失敗（`RuntimeError`）。
3. 否則是第一個 provider 關閉失敗。只因此失敗的已結清關閉可以重試，會再次關閉失敗的 provider。

## 維持不變的條件

- 一般取消保持冪等；只有 `force=True` 會重複取消。
- 正常結清保留實際的結果，每個終結事件只發布一次。撤銷只在期限到期之後發生。
- 逾時絕不回報為已結清的取消。

## 限制

只有事件迴圈還在運轉時，期限才成立。擋住迴圈的 coroutine（同步 I/O、忙迴圈）無法從迴圈內部打斷，執行緒也永遠不會被殺掉。要強制結束這種工作需要子行程的邊界，這個設計不提供。還原外部副作用與恰好一次的效果不在範圍內。被強制或放棄的關閉可能遺失輸出、略過清理，並留下已經發生的副作用。

## 程式碼中的位置

- `src/kohakuterrarium/core/agent/shutdown.py`: `ShutdownDeadline`,
  `ShutdownState`, `ShutdownReport`.
- `src/kohakuterrarium/core/agent/lifecycle.py`: `stop()`與它的各個階段.
- `src/kohakuterrarium/modules/output/router/router.py`: `revoke` / `restore`.
- `src/kohakuterrarium/core/conversation/conversation.py`: `seal` / `unseal`.
- `src/kohakuterrarium/modules/subagent/manager.py`: `request_cancel_all`.
