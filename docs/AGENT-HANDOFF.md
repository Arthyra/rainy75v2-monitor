# Agent handoff / 开发交接

**先读此文，再读具体实验文档。最后一次功能基线：2026-12-25，
`b8085c589356783753779775891f44c3af179783`（`experimental/bongocat-v4`）。**
本文件是工程状态快照，不是刷机许可；如分支已有更新，先核对实际 HEAD、差异及测试。
正式 `main` 基线 `fddb8baf94f97833ea5b36b98a167d50e783e3ec` 保持不变。

## Current commissioning status (supersedes historical snapshots below)

**4D5A is the installed IPS firmware**, not V3 or 4D57/4D58/4D59.
See [4D5A handoff](4d5a-handoff.md) for the exact model, real block verification,
normal USB return and physical capacity (3704 KiB; 636 KiB required).
The original raincloud/woodfish/Fn controls were confirmed on 4D58 and woodfish
on 4D59. Do not claim current 4D5A optical or live telemetry verification solely
from firmware verification. No main controller or receiver image was programmed.
After the earlier incomplete transfer was safely cleaned up, the authorized
2026-12-26 retry completed all 2,755 packets, device-side integrity checks,
final directory validation and release. Original S1.BIN is preserved.
Operator confirmed the physical BongoCat scene and typing response on 2026-12-26.
The same operator confirmed the two-bar monitor and Fn+-; six live frames and
normal EXIT to NATIVE passed. After the host metadata fix, five more real
frames averaged 4.47 s apart, and Fn+= handed control to CAT with no next
telemetry packet. Operator confirmed current woodfish and interaction at 01:03 local time; all four modes are now accepted on this device. Wireless and extended acceptance remain pending.
The public GUI/host remain gated; no automatic physical storage/monitor action.
The historical entries below describe earlier iterations only.

## 1. 项目目标和不可越过的边界

- Rainy75 V2 的独立 320×172 IPS 小屏：保留原厂功能（尤其动态雨云、木鱼），增加原版 BongoCat 与低负担 PC 性能监控，提供易用 Windows 控制中心。
- **不修改键盘主控（stock 0.89）、接收器（stock 0.67）或默认键位。** 不合并 main，不擅自刷屏、上传素材、启动真实监控、设置自启或改系统/驱动。真实设备动作必须经针对该动作的明确授权；离线研究不等于实际许可。
- 尽可能复用已有成熟轮子。原版猫要完整保留 AZ174/Toooooooday 的明亮场景、猫脸/手/键盘、动画、天气及布局，不再自行重画，也不采用 AZ174 需要改主控的完整菜单。
- 视觉方向尚未定：原 V3 实体仪表字小、元素太密；后来 C/D 无数字的圆环/条形布局及 E/F 场景提案均未获接受。C/D 仅是技术占位，D 是当前离线构建默认，C 是另一编译选项；不要把它们当最终美术或实机页。旧的密集 Tk 测试窗也不是产品目标：现有 compact 控制中心已独立验证，后续若调整 UI，保持简单、清晰、轻量，先给实际尺寸预览等待设计确认。优先完成工程可靠性，不在美术上反复迭代。
- 5 秒采集，60 秒真实历史，未知不伪装 0。不得安装全局键盘钩子；原版猫的临时键状态只在小屏 RAM 显示，离开后清除，不采集/持久化/上传原始按键。

## 2. 当前状态：不要混淆四条线

| 状态 | 内容 |
|---|---|
| 已实机验证 | 单台 Rainy75 V2 的历史 V3（A7/4D54），IPS 镜像 SHA256 `b28ad79531d923fd061be4c126be69ba73e9f16483d6d008711436da93476094`。完整写入读回；主控/接收器未改；13/13 次真实 DMA 完成；设备所有者后来亲眼确认正常显示、正常退出。非多机/长期稳定性证明。 |
| 目前实体 | 仍是上述 V3。Fn+- 黑屏故障已恢复（重开官方 WOBHub 后按原厂开关），因果未证实；不要主动复现。独立定位的 BE17 延时切页未立即释放监控所有权，是另一项已验证模型缺陷；V3 修复候选未装机。 |
| 已完成离线候选 | V4 4D56 原版猫/独立监控；额外的 **4D57 + BE17 修复** 完整候选为 SHA256 `8319a9dd5b21f4c91d27ed6d8c7bc13a1c2558a9f83bf83e33ac2890fe0e54d9`，540672 B，22,436/32,768 B Bank2 代码、3,236/4,096 B 状态、13 个审计 hook。该候选仅实际 ARM/RISC-V 离线模型通过，未安装也未实机验证。 |
| 已完成软件 | 实验分支 compact GUI、传感器采集、V3 会话保护、Windows x64 便携 EXE、4D57 owner/监控及 CAT/S1 安装**纯模拟**入口。通用公开 V3 物理入口仍是独立验证和明确同意后才允许；开发者曾使用同一验证算法的私有设备适配器。V4/4D57 真设备入口硬锁，不能拿 fake receipt 当实际证据。 |

详细证据：[V3 实机](v3-hardware-validation.md)；[黑屏恢复与 BE17](v3-native-screen-recovery.md)；
[V4 源与原版猫](../firmware/ips-monitor-original-cat-v4/README.md)；
[4D56/4D57 最终 BE17 离线修正](../firmware/ips-monitor-original-cat-v4/native-page-gap/README.md)；
[4D57 存储实验](../firmware/ips-monitor-original-cat-v4/storage-experiment/README.md)。

**当前模式行为：** Fn+= 是原厂轮转页；V4 的猫依赖相配的标记 S1.GIF 和 CAT.BIN；监控是独立的显式 ENTER/EXIT，不依赖壁纸，native 切页应立即让出所有权。原厂木鱼等全部页面的真实映射/当前页不能从 owner 状态猜测；4D57 的 owner 0/1/2/3/4 是 native/monitor/cat/transition/storage，native 不代表具体页。GUI 中 4D57 owner demo 仅模拟。实际 Fn 和猫目前不能宣称已经联动。

## 3. 源码和可复现验证

- `src/rainy75v2_monitor/`：采集器、预览（Pillow）、V3 runtime/串行会话、GUI/`portable`、`monitor_transport_v4_mock.py`。
- `firmware/ips-monitor-standalone-v3/`：已验证历史 V3 基线；独立 `native-page-gap/` 为未装机的 BE17 修复。
- `firmware/ips-monitor-original-cat-v4/`：原版 MIT 猫渲染器/状态机、独立监控和原厂所有权；保持基础代码与独立补丁的分层。最新 4D57 不是直接编译目录就能得到：按 [native-page-gap 指南](../firmware/ips-monitor-original-cat-v4/native-page-gap/README.md)，从固定 f085228 源码复制到独立目录，先应用 storage-4D57.patch，再应用 native-switch-4d57.patch；用精确私有输入及 LLVM/LLD 19.1.7 重建。不会修改 main、原厂输入或已验证 V3 文件。
- `firmware/ips-monitor-original-cat-v4/storage-experiment/installer-dryrun/`：CAT/S1 严格 fake-only 安装器，默认没有物理适配器，`activate_actual` 硬拒绝。不要绕过。

公开无需设备测试（在正常 Python 环境按 README 安装依赖）：

```sh
python -m pytest -q
python -m pytest -q firmware/ips-monitor-original-cat-v4/test_import_original_cat.py
python -m pytest -q firmware/ips-monitor-original-cat-v4/preflight/test_asset_storage_mock.py
python -m pytest -q firmware/ips-monitor-original-cat-v4/storage-experiment/installer-dryrun/test_asset_install_dryrun.py
python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario normal --samples 20
python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario fn
python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario storage
```

从已安装包运行；若使用源目录，设置 PYTHONPATH=src。模拟使用合成数据，不连键盘。
历史功能基线的 [Windows CI 完整执行](https://github.com/Arthyra/rainy75v2-monitor/actions/runs/51760598066)：166+5+7+20 = **198 tests + 2 subtests**，实测冻结 EXE self-test 和真实 Windows Tk 窗口 smoke 通过。4D57 精确 ARM 候选还通过 14 个原版猫完整帧逐像素匹配、10 原厂帧、10 owner 检查、4 个 D 仪表输出、20×5 秒/860 strips、BE16/BE17 native fade/DMA，以及 2755 合成存储分块和 11 失败案例。RISC-V 0.89 转发包括完整 243B 和最后 179B，硬件 UART、FAT、PWM 边界仍模拟。模型不是实机测试。
更多复现命令及已验证输入见上方 firmware 文档，尤其 [原版资源导入](../firmware/ips-monitor-original-cat-v4/ORIGINAL-CAT-IMPORT.md)。没有私有输入时先做公开单测与 no-art model，不能因此声称复现了完整猫。

## 4. Windows 使用与构建

`python -m rainy75v2_monitor.gui`：控制中心默认 idle。Preview 可读取 PC 或演示，不碰 USB。Windows x64 便携包从 [已通过的 Actions run](https://github.com/Arthyra/rainy75v2-monitor/actions/runs/51760598066) 下载（artifact 有效期 14 天），或按 [portable 构建](portable.md) 用 CPython 3.12 + PyInstaller 重建。

- 基线 ZIP：`Rainy75Monitor-windows-x64.zip`，20,423,238 B，SHA256 `a901f51f43e7956149a7485db3a3e4993f7c09b8e788f7a93951d8db403b14f4`。包内 source SHA 为 2e7debe，含 1065 个文件哈希清单与 manifest（合计 1066 个归档成员）、依赖和实际 EXE smoke 证据。此交接文档提交不改变程序，也不会重新触发路径过滤的便携 CI。
- 完整解压文件夹后双击 `Rainy75Monitor.exe`，不要仅移动 EXE；不需要 Python、新驱动、管理员权限或启动项即可打开。未经签名的实验构建，不能关闭安全保护以绕过系统提示。
- 实机监控必须另经验证；默认不枚举、不探测、不运行键盘。已有模拟 V4 owner demo、可选托盘、自启显式选择且默认关闭（登录也只打开 idle）。退出时不自动重新进入设备。
- V3 5 秒会话的断连、睡眠、WOBHub 冲突、ACK 异常、传感器失效均做保守停止，无自动重连/重 ENTER。360 个模拟采样约 30 分钟；实机连续稳定性未验收。详情 [desktop GUI](desktop-gui.md)、[生命周期](monitor-lifecycle.md)、[4D57 host 离线](4d57-host-offline.md)。

## 5. 下一任 agent：优先完成的工程事项

1. **先准备可审计的 V4 物理方案，而不是先刷。** 实际复查本机候选、原厂 recovery、历史 V3 回滚镜像及验证记录：文件是否仍存在、长度/hash/geometry 正确。只有同一单台真实 detector 曾两次得到 1024 KiB / 0x0D；不能将它推广到其他设备，也不证明真实 bootloader erase 范围。未确认实际文件及回滚路径时停止。
2. **消除物理 CAT/S1 和 4D57 运行的阻塞。** 当前固定 installer 只是严格 fake-only，真实 E4 cache 缺 nonce/token/list offset 等，不可用模拟的时间戳/序列假冒真实新 ACK。先以可靠证据解决 freshness、所有权/空闲、备份与空间、物理 FAT commit/close/list/readback/异常安全和可停止的真实 provider；另行审查 4D57 单独的运行适配器、真实安装身份及 gate。不要把此候选塞进 V3 whitelist、伪造安装 receipt 或直接调用不兼容的社区 updater。能复用成熟 MIT 工具的部分优先复用，不能因协议相似就绕开保护。
3. **分阶段真实验收（需分别明确授权）**：仅 IPS 的精确候选与回滚确认→真实目标及全量读回，激活另确认→确认原厂 Fn/云/木鱼及只读 capability/owner→单独备份/批准 CAT/S1 存储与完整性校验→最后单独启用有界 4D57 真监控，由用户目视验证，停止后恢复原厂页。完整前置和停止条件见 [physical acceptance](v4-physical-acceptance.md)。不应在真实存储/运行工具仍无可靠路径时反复刷试；不要自动恢复、自动重试或强行复现故障。无证据时明确阻塞，保留当前可用 V3。
4. **真正的运行稳定性**：在设备允许的独立试验中覆盖 Fn退出、插拔/睡眠/冲突、传感器失效和长时间低负载。记录具体 commit、候选哈希、模型/实机/视觉证据三者分别标注。当前 GUI 和便携包装已经可以使用离线模式，不要再重新造一个测试 GUI 替换它。
5. 设计需另行确认。优先保留原版猫，从现有 C/D 运行技术基线改动前先确认视觉目标、实机大小和不增加字密度。不要为了赶进度把任何未批准的图称完成。

## 6. 许可与交接卫生

[THIRD_PARTY_NOTICES](../THIRD_PARTY_NOTICES.md)；固定 [Toooooooday 程序源码 ca064806](https://github.com/Toooooooday/rainy75v2-bongocat-screen/tree/ca064806d38b6af19f1db8bfae9eb1f6c7fdd464) 与 [AZ174 参考 cfb1de5](https://github.com/AZ174/rainy75v2-screen/tree/cfb1de554a2877985bf19e3cff7c6049b1b74c2b)。程序 MIT 与美术许可不同；原版猫只能由操作者合法自备配套资源并私下导入。CAT.BIN/S1.GIF、生成图层/字体像素表、厂商原始或重构固件、差量、用户壁纸/凭据/序列号/设备日志不得提交、打进公开 EXE 或上传公开附件；保留上游代码署名及已明确许可字体 OFL。历史项目中的原厂输入哈希为重现校验，不代表许可或物理身份。私有备份的位置和获取方式由操作者单独提供，不进入 GitHub。

开发在独立实验分支提交可复现源代码，确认当前工作树没有用户未提交修改。保持已验证物理 V3 与主控不动，不合并 main。交付时说明改了什么、测试如何运行、哪些还没做；不用构造已不存在的完成状态。

## 7. 接手进展（2026-12-25，本机；以下全部是离线/模拟证据）

- **分支**：网络恢复后，本机 `experimental/bongocat-v4` 已指向远端真实 HEAD `b8085c5` 并跟踪 origin（tree 与 `handoff-local 9283137` 相同；旧 `178a393` 仍经该分支可达）。本节改动当时**尚未提交**。
- **Gate 0 复核（离线，通过）**：原厂输入、历史 V3、4D57 候选及重构 ZIP 的 SHA256 与私人交接一致。候选可由原厂输入 + 差量清单逐字节重建；原厂区 45 字节/13 个 hook 均为 Thumb BL 并落入 `0x08080000..0x080857A4`；19 个原生 LVGL 素材逐字节不变。原厂输入按 FF 填充到 507904 B 的 SHA256 `07c743855a1d28611c0fc3f1c4c65d86af0ea767b02049d5f71c91e992c2f8b9` 与社区公开的 `images/restore-screen/rainy75v2-ips-restore.bin`（Toooooooday ca064806 `SHA256SUMS.txt`）相同，可作为原厂 0.02 恢复镜像；它**尚未在本机刷过**，历史 V3 镜像才是本机实际刷过的回滚目标。
- **4D57 监控适配器（公开源码，未实机）**：`monitor_transport_v457_serial.py` 复用 V3 串行算法，增加 ID7 owner 只读查询。主控 0.89 只缓存最新一条 ACK，两次同形的 owner 应答无法区分，所以 owner 值只在先读到一条 ID5 可见性应答、随后出现 EF 时才采信。原生切页导致的解除按 V3 语义视为“干净解除”（能力协商保持，需显式重新 ENTER）。`v457_runtime.py` 是独立的安装镜像断言与实时入口：默认 dry-run；`--live --read-only` 只读能力与 owner，不 ENTER、不发遥测；监控边界只放行 ID0/1/2/3/4/5/7，存储命令 ID8/9/10 与原厂文件帧一律拒绝。`v3_runtime.py` 只做了行为保持的参数化（描述符读取拆出 `_windows_caps`、边界增加默认为空的额外只读 ID 集合），V3 白名单未变。测试用假总线和假 HID，不连键盘。
- **私有 4D57 更新器（不在仓库）**：`%LOCALAPPDATA%\Rainy75V2Monitor\offline-ips-preflight-2026-12-25\v457_updater_private.py` 及同目录测试。复用 detector/V2/V3 在本机实际用过的 IAP 辅助函数与 V3 审计；溯源锚定磁盘上的历史同机凭证（按 SHA256 固定，属历史记录而非新凭证），boot 身份须与当时观测值及物理位置一致。`4D57`、`V3_ROLLBACK`、`STOCK_RECOVERY` 三种写入各有独立的显式动作字符串，每种在一个上下文里至多一次；激活另需独立授权，只发一次 END。PnP 查询使用 PowerShell 7。测试用假设备，未连键盘。
- **仍未完成/未验证**：CAT/S1 存储适配器仍只有 fake-only 版本；真实 E4 时序、FAT 提交、4D57 在实机上的 owner 行为与 Fn 联动均未验证；E2 之后 owner 必须为 monitor 的判定在真机上是否过严未知（过严只会保守停机）。任何刷写、HID 命令、上传、真实会话仍需逐项明确授权。
- **存储适配器的既定方向（未实现）**：沿用社区 `writeAsset`/`listFiles` 的实证帧格式与顺序（OP 暂停语义由 4D57 的 ID8/ID10 取代），用“前一条应答 sub 不同”的过渡和 4D57 的 ID9 状态回读来确认应答新鲜，替代真实 E4 无法提供的请求 token；LIST 的相邻字之间插入一次 sub 10 头部读取作为屏障。S1 覆盖前仍需操作者自备原壁纸并单独授权。

## 8. Current 4D5A source and validation

- Firmware patches remain versioned: [4D58 capacity](../firmware/ips-monitor-original-cat-v4/capacity-4d58/README.md), 4D59 native/DMA quiescence, and [4D5A raw FAT and commit](4d5a-handoff.md). Apply in order to the exact prior version, not directly onto an arbitrary checkout.
- The 4D5A host capacity reader and GUI receipt inspection are published as source-only scaffolding, not live access authorization. Separate runtime and transport gates remain closed. Private program/activation receipts and binaries stay local.
- Host regression: 252 tests + 56 subtests; storage dry-run: 42 tests + 5 subtests. These are not hardware verification.
