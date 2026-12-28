---
title: 把 Drive 还给它的生物
summary: 停止对话时 Drive 保留什么，以及没了归属的 Drive 怎么还给它的生物。
tags:
  - guides
  - drive
  - sessions
---

# 把 Drive 还给它的生物

这一页给运行带 [Drive](goal.md) 的 KT、发现某个 Drive 没有生物在做的人看：停止时保留了什么，以及怎么把这样的 Drive 还给它的生物。

停止一个对话，会把整个团队卸载。生物 ID、关系图 ID、频道，以及每个 Drive 的所有者、范围、指派和生命周期状态都保留。明确移除一只生物才算删除，按常规规则处理没有归属、没有指派对象的 Drive。Studio 和 laboratory worker 挂接对话记录时，也会在返回前先绑定好 Drive 的存储，包括挂接之前在内存里建的那些记录。

worker 上的对话卸载失败时，可以用同一个关系图 ID 和保存路径重试。超时不能说明 worker 还在运行：休眠标记会一直保留，直到重试确认已经卸载。主控端和 worker 两边都要支持卸载操作；不支持的 worker 返回错误，不会退回到逐只删除生物这种破坏性做法。

本机卸载如果在移除成员之前失败，引擎恢复对 Drive 的管理，并重启尝试之前在运行的生物；被你明确停止的仍保持停止。恢复也失败，或者期间团队结构发生了并发变化，会明确报出来；处理掉那个问题后，再停止一次或显式重启对话。被打断的轮次不回滚，Drive 恢复后仍是“至少投递一次”的语义。

<a id="失去所有者的-drive"></a>

## 没有归属的 Drive

继续对话时，KT 不会猜一个没有归属的 Drive 属于哪只生物。界面上显示的“所有者 → 被指派者”箭头不是身份迁移记录。只凭名字相同是不够的，尤其是好几只生物用同一份配置时。动手修之前，先从保存的记录和它的当前关系图清单（manifest）里确认旧 ID 和现在的 ID。

仓库里有一个离线工具，一次修一个 Drive。在当前 Python 环境所安装的那份源码目录里运行它。先停止对话，并确认没有进程持有记录文件的写锁。然后预览：

```sh
python scripts/repair_drive_identity.py --session /path/run.kohakutr \
  --drive-id DRIVE_ID --old-creature-id OLD_ID --creature-id CURRENT_ID
```

预览是只读的。核对所有者、范围、指派、状态和 revision。转移所有权是单独的一项：只有旧生物确实拥有这项任务时，才在预览和应用两步都加上 `--transfer-owner`。按预览到的那个 revision 应用：

```sh
python scripts/repair_drive_identity.py --session /path/run.kohakutr \
  --drive-id DRIVE_ID --old-creature-id OLD_ID --creature-id CURRENT_ID \
  --transfer-owner --expected-revision REVISION --apply
```

应用时它拿到记录文件的写锁，把两个 SQLite 数据库（含已提交的 WAL 数据）备份到 `drive-repair-backups/`。身份字段在一个事务里改完，用新的生命周期 epoch 挡掉过时的投递，并写一条审计记录。状态及状态原因、创建者、原始范围都保留。对已经修好的再运行一次，记录不会再有变化。

受阻（blocked）和暂停（paused）的 Drive 修完仍是受阻和暂停。在通过正常的 Drive 控件明确让它继续之前，先看看它之前尝试过什么：投递是至少一次的，已经放行的那次尝试可能已经产生了副作用。这个工具不启动引擎，也不执行 Drive。

下列情况会被拒绝：已结束的 Drive、目标不存在、范围与指派冲突，以及旧生物仍然存在的映射。没有清单的旧记录，要先**以副本方式**恢复并关闭 Drive 投递；停止它，让当前清单写下来，然后重新核对映射。证据不足，或者关系图范围和指派对不上时，不要动这条记录，留给人工排查。不要仅凭名字就清掉受阻原因或激活一个没有归属的 Drive。

要回滚时，保持对话处于停止状态，从同一个备份目录恢复两个文件。有运行时打开着任一数据库时，不要替换它。
