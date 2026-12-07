# 新家用机部署记录

机器：锐龙 5 9600X / 16 GB / Windows 11 专业版 24H2，Docker Desktop 4.99（WSL2），资料包位置 `D:\nfi\NFI_newpc_20261122\`。
网络：**只有 Wi-Fi**（出租房没有网线，用户 2026-11-22 决定取消「用有线网」这一项）。

## 机器人

| 项目 | n7_original | n7_x7safe_dryrun |
|---|---|---|
| 容器名 | `n7_original_dryrun` | `x7safe_home_dryrun` |
| **启动时间（UTC）** | **2026-11-22 15:44:40** | **2026-11-22 16:15:48** |
| 策略 | NostalgiaForInfinityX7 v17.5.226 | NostalgiaForInfinityX7Safe（X7 v17.4.543 + 安全层） |
| 策略 sha256 | X7 `30c76ec2a06704db72b6fc3f386bddc2997c2d92462895d7bd01a98252f45e6d` | X7 `bfe78d11c1560a44eae7ebf03070a67cd98f6299a154f9d9d9754c2566566433`；X7Safe `5cd599e272d17b684a2fac57029026060232c09d8f702d817f9bdb1a71206d40` |
| 镜像 | `freqtradeorg/freqtrade:2026.7` | 同左 |
| 镜像 digest | `sha256:da3428fde0f7f9f976eaafba8abc7eba42bf978f23e4808347e15d476ad9a643` | 同左 |
| freqtrade / Python / CCXT | 2026.7 / 3.14.6 / 4.5.68 | 同左 |
| 本金 | 10000 USDT（dry-run） | 10000 USDT（dry-run） |
| 白名单 | 101 个币 | 101 个币 |
| 交易所止损单 | 不挂 | 挂（`stoploss_on_exchange: true`） |
| 数据库 | `user_data/tradesv3.n7-original.sqlite` | `user_data/tradesv3.x7safe-home.sqlite` |
| 网页接口 / Telegram | 关 / 关 | 关 / 关 |
| 自动重启 | `restart: unless-stopped` | 同左 |

启动前资料包核对：`ALL OK (26 files)`（E 盘原件和 D 盘副本各核对一次）。策略和配置文件都没有改动。

## 第三个机器人：合约模拟盘 `futS5_dryrun`（2026-11-23 加）

| 项目 | 内容 |
|---|---|
| 容器名 | `futS5_dryrun` |
| **启动时间（UTC）** | **2026-11-23 05:46:17**（容器启动；05:46:22 状态 RUNNING，05:48:09 第一次心跳） |
| 策略类 | `FutS5Guard`（`X7SafeFutures.py`）= X7 v17.4.543 + X7Safe 安全层，5 倍，回撤 40% 刹车 |
| 策略 sha256 | X7 `bfe78d11c1560a44eae7ebf03070a67cd98f6299a154f9d9d9754c2566566433`；X7Safe `5cd599e272d17b684a2fac57029026060232c09d8f702d817f9bdb1a71206d40`；X7SafeFutures `028d619efdea2e19f0cd687da3b31d29d21e88c70d3957f1d7ae622cb31273ee` |
| 镜像 / digest | `freqtradeorg/freqtrade:2026.7` / `sha256:da3428fde0f7f9f976eaafba8abc7eba42bf978f23e4808347e15d476ad9a643`（和另外两个相同） |
| 交易 | 币安 U 本位永续合约，**5 倍，逐仓**（`trading_mode: futures`、`margin_mode: isolated`，用 `freqtrade show-config` 核对过） |
| 本金 | 10000 USDT（dry-run），最多 4 笔 |
| 白名单 | **84 个币**（121 个里有 37 个已下架或不兼容，和回测一样） |
| 交易所止损单 | 挂（`stoploss_on_exchange: true`） |
| 数据库 / 刹车状态 | `user_data/tradesv3.futs5.sqlite` / `user_data/futs5guard_state.json` |
| 网页接口 / Telegram | 关 / 关 |
| 资料包 | `D:\nfi\NFI_futS5_20261123\`，E 盘原件和 D 盘副本各核对一次，都是 `ALL OK`（18 个文件） |

## 空档

旧家用机 2026-11-14 坏掉，两个参考机器人从 11-14 到上面的启动时间之间**没有数据**。两个都是从 10000 USDT 重新开始。

## 变更记录

| 时间（UTC） | 事件 |
|---|---|
| 2026-11-22 15:44:40 | 启动 n7_original_dryrun |
| 2026-11-22 16:15:48 | 启动 x7safe_home_dryrun（N7 正常运行 30 分钟后） |
| 2026-11-23 约 01:04 | 用户重启电脑做恢复测试。两个机器人最后心跳 01:03:18 / 01:03:44 |
| 2026-11-23 01:07:37 | 两个容器自己恢复（Docker 开机没自启，手动打开 Docker 后容器自动起来）。停了约 4 分钟。数据库保留，没有交易受影响（当时 0 笔） |
| 2026-11-23 01:15 → 01:19:14 | 第二次重启测试。Docker 仍未自启，手动打开后容器恢复，停约 4 分钟。加了「启动」文件夹快捷方式 |
| 2026-11-23 01:33:46 → 02:08:29 | 关机 + 断电测试。Docker 和两个容器全部自己恢复，停约 35 分钟（电脑关着的时间） |
| 2026-11-23 02:09:46 → 02:20 | 开机后币安断开实时推送（code 1008），机器人改用普通接口，02:20 起恢复正常 |
| 2026-11-23 04:12 | 加了检测程序 `D:\nfi\monitor\monitor.ps1`（只读，不碰机器人）。计划任务 `\NFI\NFI_monitor` 每 5 分钟运行一次（每个 5 分钟的第 2 分 30 秒）。结果看 `D:\nfi\monitor\当前状态.txt`、`events.log`、`每日汇总.md` |
| 2026-11-23 04:30:41 → 04:32:52 | 用户关机拔移动硬盘 E 盘（WSL 的 Plan9FileSystem 一直占着 E 盘，开机状态下弹不出）。停约 2 分钟。04:31:24 开始关机，但 Windows 记为**非正常关机**（Kernel-Power 41，没有 1074），可能是还没关完就断了电。两个数据库 `pragma quick_check` = ok。开机后又出现币安 1008 断开（04:32 和 04:45 两批），心跳没断，04:47 起 0 错误。检测程序正确记下了这次停机 |
| 2026-11-23 05:45 | 启动合约机器人前测基准：两个现货机器人每根 K 线约 6 秒（峰值 98%），和以前一样 |
| 2026-11-23 05:46:17 | 用户同意后启动 `futS5_dryrun`。Dry run、合约逐仓、84 个币、`GUARD start dd=0.4 persist=True`、每分钟心跳、0 错误 |
| 2026-11-23 约 05:50 | 检测程序加上 futS5_dryrun（仍只读）：另外读 `futs5guard_state.json`（`tripped` 变 true 写【注意】），数据库里平仓原因有 `liquidation` 写【注意】，刹车拦住加仓写【注意】，任何机器人超过 24 小时没心跳写【注意】。`status.csv` 换了新表头，旧文件另存为 `status.csv.before_…` |
| 2026-11-23 05:50 → 06:36 | 三个机器人一起跑，观察 1 小时（K 线 05:50、06:05、06:20、06:35，每约 2 秒采样一次）。两个现货机器人：8 / 6 / 6 / 6 秒（05:50 那根多 2 秒，是合约机器人刚启动后的第一根，之后都和基准一样）。合约机器人：每根约 2～4 秒，在 K 线后约 10 秒才开始算，和现货机器人的计算不重叠。内存：n7 约 790 MB，x7 约 750 MB，futS5 约 540 MB，整机剩 6.9 GB。三个机器人 0 ERROR，心跳不断。刹车状态 peak=10000，tripped=false。原始数据 `D:\nfi\setup_logs\cpu_three_bots.csv` |
| 2026-11-23 08:00 → 08:02、08:15 | 只有 n7 在 4 小时 K 线收盘时被币安断开实时推送（closing code 1008），共约 840 条 ERROR，改用 REST，心跳没断。x7safe、futS5 0 条 |
| 2026-11-23 约 11:00 | 更新后的回报和「给主电脑的话」拷到 E 盘 `回报_新家用机_20261123\` |
| 2026-11-24 02:02 | 用户同意后设 Windows 更新策略：`HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU` NoAutoUpdate=0、AUOptions=2（= 组策略「配置自动更新」启用，2 - 通知下载和自动安装），gpupdate 成功。原来已有的暂停（11-14 → 12-19）保留。实验结束后（约 2027-01-20）删掉这两个值即可恢复。脚本和日志 `D:\nfi\setup_logs\set_wu_notify.*` |
| 2026-11-30 | 键盘到了，但**用户决定不进 BIOS**（不设来电自动开机，不设风扇固定转速）。后果：停电再来电后电脑不会自己开机，要有人按电源键，停机时间 = 停电时间 + 到有人按键为止 |
| 2026-11-24 20:25:19 → 11-25 14:00:36 | futS5 第 1 笔交易：RLC 做空 5 倍，标签 562，平仓 `exit_short_rebuy_d_1_130`，+26.99 USDT（+7.2%）。信号到下单 0.09 / 0.4 秒，K 线收盘到下单 19 / 37 秒 |
| 2026-12-03 起 | 三个机器人开始交易。12-04 22:15～23:55 行情急跌急涨，x7safe 止损 3 笔，futS5 止损 2 笔（BCH 末日止损 −633.97）。刹车没触发（12-05 05:40 dd 0.0599） |
| 2026-12-05 约 12:30 | 只读导出全部交易记录到 E 盘（SanDisk）`三个策略交易记录_截至20261205\`；HANDBACK_2 加第 11 节，连同「给主电脑的话」拷到 E 盘 `回报_新家用机_20261205\` |
| 2026-12-01 | 拷只读代码副本给用户看：`D:\nfi\查看用_合约代码_副本\`、`D:\nfi\查看用_现货安全版代码_副本\`（原件没动）。写第二份回报 `HANDBACK_2_给主电脑_2026-12-01.md` |
