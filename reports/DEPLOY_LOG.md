# 服务器部署记录（dry-run 机器人）

服务器 `<服务器IP>`（云服务器）。这里按时间记录对服务器上运行代码或配置的每一次改动。
**分析 dry-run 数据时，以每条记录的「生效时间」为界分段，不要把不同规则下的交易混在一起统计。**
同一份记录也放在服务器上：`/opt/nfi/DEPLOY_LOG.md`。

## 当前状态（随每次部署更新）

| 项 | 值 |
|---|---|
| 运行中的策略文件 | `/opt/nfi/user_data/strategies/NostalgiaForInfinityX7Safe.py` |
| 加载进内存的版本 | **#4（N25 + E10），2026-10-25 07:15:20 UTC 起**（07:28 演练时重启过一次，当前 PID 1141453） |
| 每周重启 | `nfi-dryrun-restart.timer`，周日 03:17 UTC（随机延迟 ≤ 5 分钟）；**有持仓时跳过**，顺延一周 |
| 确认当前加载的是哪版 | 重启时间 `systemctl show nfi-dryrun -p ActiveEnterTimestamp` 晚于该版的部署时间，即已加载 |

## X7Safe（`nfi-dryrun.service`）

| # | 部署时间（UTC） | 生效时间（UTC） | 改动 | 文件 sha256 | 部署前备份 |
|---|---|---|---|---|---|
| 0 | 2026-08-24 | 2026-08-30 23:50 首笔 | dry-run 启动：X7Safe（doom 止损接线、30 天时间止损、grind 预算 0.5、百分比仓位） | `eb879d…` | — |
| 1 | 2026-09-30 05:27 | 2026-09-30 05:28（手动重启） | confirm_trade_exit 放行 stoploss_on_exchange 的止损，修 emergency_exit 竞态；同时加了每周受控重启 | `7852fb…` | `.bak-20260930052733` |
| 2 | 2026-10-17 12:04 | 2026-10-18 03:19（每周重启） | 只改统计和日志：SAFE-TRIGGER 汇总改为每小时从 trades 表统计，重启不清零 | `de52d5…` | `.bak-20261017120411` |
| 3 | 2026-10-18 15:48 | **2026-10-25 07:15:20（空仓时手动重启）** | MaxDrawdown 保护改为按账户权益计算（`calculation_mode: equity`，E10），去掉误报 | `150278…` | `.bak-20261018154834` |
| 4 | 2026-10-18 16:47 | **2026-10-25 07:15:20（与 #3 同时）** | **N25：非 rebuy 交易的硬止损从首仓价 −15% 放宽到 −25%**，rebuy 仍为 −15%；新增 `HARD-STOP-SET` 日志行 | `5cd599…` | `.bak-20261018164737` |

各次改动的依据与回测，见 `reports/REBUY_AB_PARITY_2026-10-17.md`：#1 见文件内第 9 节注释，#2 见第 18.3 节，#3 见第十九、二十节，#4 见第十四~十七、二十一节。

回滚通用命令（把 `<备份>` 换成上表的备份文件名，然后等下次重启，或手动 `systemctl restart nfi-dryrun`）：

```bash
install -o nfi -g nfi -m 644 /opt/nfi/user_data/strategies/NostalgiaForInfinityX7Safe.py.<备份> /opt/nfi/user_data/strategies/NostalgiaForInfinityX7Safe.py
```

### 生效情况追记

- **2026-10-25 03:17 UTC：** 每周重启**被跳过**。`nfi_safe_restart: 1 open trade(s) - skipping restart`，当时持有 AVA/USDT（tag 64，03:55 以 +1.92% 平仓）。
  #3、#4 仍未加载，进程仍是 10-18 03:19 起的 PID 977055；下次自动尝试是 2026-11-01 03:17 UTC。
  07:13 UTC 检查时已空仓。
- **2026-10-25 07:15:20 UTC：用户确认后手动重启，#3（E10）与 #4（N25）生效。**
  - 重启前三重确认空仓：DB 持仓 0、未完成订单 0、API `count` 返回 current 0；线上文件 sha256 为 `5cd599…`；
  - 用服务器自带的 `/opt/nfi/scripts/nfi_safe_restart.py` 重启，它会再检查一次持仓（输出 `no open trades - restarting`）；
  - 重启后：新 PID 1140593，`ActiveEnterTimestamp` 为 07:15:20，NRestarts 0；
  - 启动日志：`Strategy using use_custom_stoploss: True`（只有 #4 的代码会打开它）、`stoploss: -0.15`、
    MaxDrawdown / Cooldown / StoplossGuard 三个保护都已加载，`Dry run is enabled`；
    `__pycache__` 里的 X7Safe 字节码在 07:15:32 重新编译，确认加载的是新文件；
  - 07:16:44 心跳 `state='RUNNING'`；SAFE-TRIGGER 汇总正常输出
    （doom 4 / emergency_exit 4 / 交易所侧止损 6 / 补丁放行 2）；重启后没有任何 ERROR 或 Traceback；
    服务内存 791 MB，系统可用 692 MB。
  - **dry-run 新样本从 2026-10-25 07:15:20 UTC 开始**：此后新开的交易适用 N25 + E10，之前的 72 笔（−756.31 USDT）属于旧规则。
  - **还没完成的验证：** 交易所侧止损单是否直接挂在 −25%。要等第一笔非 rebuy 交易成交后，按 #4 第 1~3 点检查。
    **→ 2026-10-29 已验证通过**（GTC/USDT #74，交易所止损 ×0.750），见下文「监控」一节的追记。
- **2026-10-25 07:27~07:30 UTC：应急手册演练**（`scripts/deploy/RUNBOOK_EMERGENCY.md` 第 6 节），两个机器人都空仓。
  NFI 与 Combined_V3 各停一次、启动一次；代码没有改动，仍是 #4。NFI 新 PID 1141453（07:28:12 启动），
  Combined_V3 容器重启一次。演练期间没有任何交易，dry-run 新样本的起点仍是 07:15:20。

### #4 N25 详细记录

- **部署前校验（本地）：**
  - 新 X7Safe 在 W1 上与预注册测过的 `X7SafeOtherStop25` **逐笔完全相同**（同为 E10 底座，479 笔，13620.39 USDT）；
  - 止损价 / 首仓价：非 rebuy 0.750，rebuy 0.850；`HARD-STOP-SET` 日志 299 行，等于非 rebuy 交易数；
  - 与 #3 合并后的 18 个月回测：+135.45%，回撤 10.29%，收益/回撤 13.2，Sharpe 2.87
    （只有 #3 时为 +126.15% / 10.75% / 11.7 / 2.79）。
- **部署前校验（服务器）：** 线上文件为 #3 的 `150278…`；上传文件 hash 一致；服务器 venv 编译通过；
  `stoploss_from_absolute` 导入可用；diff 只有 N25 逻辑和注释更正。
- **部署后：** 新文件 `5cd599…`，属主 nfi:nfi 644；服务未重启（PID 977055），心跳正常。
  部署时持有 GTC/USDT（tag 65，rebuy 交易，不受 N25 影响）。
- **dry-run 样本分段：** 生效重启之后**新开的**非 rebuy 交易才适用 −25%；重启前已开的仓位止损不变。
  统计 N25 的 dry-run 表现，只看 `open_date` 晚于生效重启时间的交易。
- **生效后要盯的（回测验证不了的部分）：** 交易所侧止损单能否在首仓成交后直接挂在 −25%。
  1. 日志里出现 `HARD-STOP-SET [...] other -25% of first entry X -> stop Y`：
     `grep HARD-STOP-SET /opt/nfi/user_data/logs/dryrun.log | tail`
  2. 每笔持仓的「DB 止损价 / 首仓价」和「交易所止损单价 / 首仓价」（已在服务器上实测可用，2026-10-18 部署时
     GTC rebuy 单两项都是 0.85）。生效后，非 rebuy 交易两项都应为 **0.75**，rebuy 为 0.85：

     ```bash
     python3 - <<'EOF'
     import sqlite3
     c = sqlite3.connect('file:/opt/nfi/user_data/tradesv3.dryrun.sqlite?mode=ro', uri=True)
     first = "(select coalesce(o2.average,o2.price) from orders o2 where o2.ft_trade_id=t.id and o2.ft_order_side='buy' and o2.status='closed' order by o2.id limit 1)"
     q = f"""select t.pair, t.enter_tag, round(t.stop_loss/{first},3),
       (select round(o.stop_price/{first},3) from orders o where o.ft_trade_id=t.id and o.ft_order_side='stoploss' and o.status='open' order by o.id desc limit 1)
       from trades t where t.is_open=1"""
     for r in c.execute(q): print(r)
     EOF
     ```
  3. 如果非 rebuy 交易的第二项（交易所止损单）停在 0.85 而不是 0.75，说明 freqtrade 没有按预期撤单重挂，
     需要回滚到 `.bak-20261018164737`。
- **回滚：** `install -o nfi -g nfi -m 644 /opt/nfi/user_data/strategies/NostalgiaForInfinityX7Safe.py.bak-20261018164737 /opt/nfi/user_data/strategies/NostalgiaForInfinityX7Safe.py`
  （回到只有 #3 的版本），然后重启。

## 监控：Telegram 推送（2026-10-25 14:24 UTC 启用）

方案见 `reports/MONITORING_PLAN.md`（B 方案：服务器脚本 + Telegram）。**只读**：不连机器人 API，不改任何配置，只读 systemd / docker 状态、日志尾部和 sqlite（只读模式）。

| 项 | 内容 |
|---|---|
| 脚本 | `/opt/nfi/scripts/tg_monitor.py`（仓库 `scripts/deploy/tg_monitor.py`） |
| 凭据 | `/root/.tg_monitor.env`（600，只有 root 可读）：`TG_TOKEN` 由用户自己写入，`TG_CHAT_ID` 由脚本从 getUpdates 自动获取并保存。Claude 没有接触 token |
| 3 日报 | `tg-monitor-report.timer`：每天 01:00 UTC（北京 09:00）检查，距上次 ≥ 3 天才发。首次 2026-10-25 14:24 手动发送，下次约 10-29 09:00（北京） |
| 告警 | `tg-monitor-alert.timer`：每 10 分钟检查，只在异常时发，同一条 6 小时内不重复。异常条件：服务停止、心跳 > 10 分钟、新的报错类型（排除每天 00:04 的 asyncio 噪音）、可用内存 < 200 MB、磁盘 > 85%、单笔亏损 > 100 USDT、本期合计亏损 > 2%、N25 普通交易的交易所止损不在 ×0.75 |
| 状态文件 | `/var/lib/tg_monitor/state.json`（上次报告时间、上次告警检查时间、已发告警） |
| 停用 | `systemctl disable --now tg-monitor-report.timer tg-monitor-alert.timer` |

| # | 时间（UTC） | 改动 | 脚本 sha256 | 部署前备份 |
|---|---|---|---|---|
| M0 | 2026-10-25 14:01 | 启用 | `afca14…` | — |
| M1 | 2026-10-29 05:36:14 | 修误报和漏报，详见 `reports/TG_MONITOR_ISSUES_2026-10-29.md`：读日志时接上 logrotate 转存的 `.1`（修每天 00:00 UTC 的「心跳找不到」误报）；按规则发生的亏损（如 doom 止损 −8%）改发「ℹ️ 提示」而不是告警；N25 检查改为看新规则下所有普通交易（含已平仓），`HARD-STOP-SET` 连旧日志一起数；websocket 行情报错不再告警；健康图标只看健康项；一次性事件只发一次，去重改用固定标识。**只改监控脚本，机器人没有重启，策略没有改动。** | `90a63a…` | `/opt/nfi/scripts/tg_monitor.py.bak-20261029053614` |
| M2 | 2026-11-24 10:24:07 | 修 N25 误报「N25 可能没生效：ALGO/USDT 交易所止损在首仓价 ×0.827」。原因见下面的追记：加仓以后 freqtrade 按**新的均价**重算止损，旧检查只拿首仓价比。新检查：普通交易的交易所止损只要在首仓价或均价的 ×0.75 附近（≤ 0.8）就算正常，两者都 > 0.8 才告警。上线前用只读 dry 模式对比：新旧版本对其余 20 笔的判断完全一样，只有 ALGO 从告警变成正常。**只改监控脚本，机器人没有重启，策略没有改动。** | `c30bca…` | `/opt/nfi/scripts/tg_monitor.py.bak-20261124102407` |

- **2026-10-29：N25 已验证生效。** N25 生效后第一笔普通交易 #74（GTC/USDT，tag 6，10-28 12:40:45 开仓）：
  `HARD-STOP-SET` 日志在开仓 1 秒后出现；数据库止损价和交易所止损单（#264，只有这一张）都是首仓价 ×**0.750**，
  说明交易所止损是直接挂在 −25%，不是先挂 −15%。该笔 10-29 00:37:37 被 doom 止损以 −8.08%（−112.21 USDT）平仓，属规则内。
  对照：rebuy 交易 #73（GTC，tag 62）的交易所止损在 ×0.850。之前 3 日报写「HARD-STOP-SET 0 条」是监控脚本的漏报（M1 已修）。
- **2026-11-24：ALGO 那条「N25 可能没生效」是误报，N25 在生效（M2 已修监控）。** 交易 #91（ALGO/USDT，tag 120，普通交易）：
  - 11-20 15:25 首仓 3730 个 @0.0733，`HARD-STOP-SET` 把止损设在 0.054975（−25%），交易所止损 0.055；
  - 11-21 14:25 X7 grind 卖出 3621 个 @0.0748，剩 109 个，交易所止损重挂在 0.0551；
  - 11-24 04:01 X7 grind 加仓 4060 个 @0.0808，均价变成 0.0806。freqtrade 在 `recalc_trade_from_orders` 里用同一个止损比例（−24.98%）按新均价重算，止损只能上移，于是到了 0.0606 = **均价 ×0.752**（首仓价 ×0.827）。
  - 回测走的是同一段 freqtrade 代码，所以这和 N25 回测里的行为一致，不是偏差。X7Safe 代码注释里也写了「later DCA recalcs reuse」止损比例。

## Combined_V3（Docker `combined_v3_dryrun`）

| # | 时间（UTC） | 改动 |
|---|---|---|
| 0 | 2026-09-06 08:49 | 容器启动（Combined_V3，钱包 1000，max_open_trades 5）。此后没有改动 |
| — | 2026-10-25 07:28 | 应急手册演练：`docker stop` / `docker start` 各一次，代码和配置没有改动 |
