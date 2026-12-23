---
title: 会话停止后恢复 Drive 的身份
summary: 停止会话时 Drive 与 goal 会保留什么，以及怎么把失去所有者的 goal 还给它的生物。
tags:
  - guides
  - drive
  - sessions
---

# 会话停止后恢复 Drive 的身份

停止 Studio 会话会卸载它的整张图，并保留存下的生物 ID、图 ID、频道，以及 Drive 的所有者、范围、指派与生命周期状态。明确移除生物等于删除它，依一般规则使 Drive 失去所有者或指派。Studio 与 laboratory worker 接上会话时，也会先绑定 Drive 的保存再返回，包括接上之前在内存里创建的记录。

worker 上的卸载可以用同一个图 ID 与存下的会话路径重试。超时不代表 worker 还在运行：休眠标记会留着，直到重试确认已卸载。控制端与 worker 都必须支持卸载操作；没有这个操作的 worker 会返回错误，不会退回逐只删除生物的做法。

本机卸载在删除成员之前失败时，引擎会恢复 Drive 管理，并重启先前在运行的生物；明确停止的生物保持停止。恢复失败或同时发生的拓扑改变会明确报告；处理那个失败之后，再停止一次或明确重启会话。被中断的回合不会回滚，Drive 的恢复保持至少一次的送达语义。

## 失去所有者的 goal

恢复时不会猜测失去所有者的 Drive 属于哪只生物。画面上从所有者到指派对象的箭头不是身份变动的记录。只有名称相同并不够，尤其是多只生物共享一份设置时。修复之前，先从存下的会话与它的实时图 manifest 确认旧的与当前的 ID。

仓库里有一个离线、一次修复一个 Drive 的工具。从安装在当前 Python 环境的 checkout 运行它。先停止会话，并确认没有进程持有它的写入锁。预览：

```sh
python scripts/repair_drive_identity.py --session /path/run.kohakutr \
  --drive-id DRIVE_ID --old-creature-id OLD_ID --creature-id CURRENT_ID
```

预览是只读的。检查所有者、范围、指派、状态与 revision。转移所有者是另一件事：只有旧生物真的拥有这项承诺时，才在预览与应用时都加上 `--transfer-owner`。应用刚才预览的那个 revision：

```sh
python scripts/repair_drive_identity.py --session /path/run.kohakutr \
  --drive-id DRIVE_ID --old-creature-id OLD_ID --creature-id CURRENT_ID \
  --transfer-owner --expected-revision REVISION --apply
```

应用时会取得会话的写入锁，并把两个 SQLite 数据库（包括已提交的 WAL 数据）备份到 `drive-repair-backups/`。它在一个事务里修改身份字段，以新的生命周期 epoch 挡下过时的送达，并写下审计记录。状态与状态原因、创建者与来源范围都保留。对已完成的修复再运行一次，不会再改动记录。

blocked 与 paused 的 goal 仍是 blocked 与 paused。用一般的 Drive 控制明确恢复之前，先检查它们先前的尝试：送达是至少一次，已接受的尝试可能已经生成副作用。这个工具不会启动引擎，也不会运行 goal。

已结束的 goal、不存在的目标、互相冲突的范围／指派，以及旧生物仍然存在的对应，都会被拒绝。没有 manifest 的旧会话必须先**以副本**恢复，并停用 Drive 送达；停止它，让当前的 manifest 存下来，然后再确认一次对应。证据不足，或图的范围与指派不一致时，不要动那笔记录，留待人工调查。不要只凭名称就清除 blocked 的原因或启用失去所有者的 Drive。

要回滚时，保持会话停止，并从同一个备份目录还原两个文件。运行时打开任何一个数据库时，不要替换它们。
