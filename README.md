# rainy75v2-monitor

> **实验项目 · 已开展单台实机实验，尚未通过长期稳定性验收。** PC 采集、冰蓝仪表与屏幕端 ARM 模型已测试；仅在一台确认型号的键盘上分阶段写入 IPS 实验固件，原主控和接收器未修改。V3 已在优化主机轮询后连续通过 13 次实机 DMA 完成回执（约一分钟），后续独立会话由设备所有者目视确认仪表盘正常显示并正常退出。长期稳定性与其他批次尚未验证。公开 CLI 默认离线；独立实验运行入口只接受已经核验安装的精确 V3，不提供刷机功能，不是可直接刷入的正式固件。仓库不包含厂商固件、私有差量或用户素材。

面向 **WOB Rainy75 V2（320×172 TFT 小屏）** 的开源 PC 性能监控、锁定键状态与动态像素桌宠伴侣原型。

> 状态说明：当前为 `v0.1.0` 实验原型。数据采集、320×172 预览和协议已通过单元测试；单台实机试验的证据与局限见 [V3 实机验证](docs/v3-hardware-validation.md)。

## 功能设计

- **硬件性能采集（无 12 小时限制）**
  - 默认优先读取 **LibreHardwareMonitor** 自带的 Remote Web Server（`http://127.0.0.1:8085/data.json`），可拿到 CPU/GPU 占用、**功耗（W）**、温度与内存。
  - 若未开启 LHM，自动降级补齐为 **`psutil`**（CPU/RAM/上下行网速，免管理员）+ **`nvidia-smi`**（N 卡占用/功耗/温度，免管理员）。
- **零钩子键盘辅助状态**
  - Windows 下通过只读 `GetKeyState` 获取 **Caps Lock / Num Lock / Scroll Lock** 状态，不安装全局键盘钩子。
  - 预留 `OP 11` 接口读取键盘自身电量、充电标志与连接模式（USB / 2.4G / BT）。
- **5 套去模板化的 320×172 主题**
  - `iceblue`（默认）：冰蓝双环，环内显示 CPU/GPU 占用率，独立的最近 60 秒曲线。
  - `minimal`：纯黑无边框硬件仪表（大号数字 + 极细分隔线 + 电池图标）。
  - `paper`：暖米白电子纸网格（单一朱砂橙强调色 + 竖格刻度条）。
  - `terminal`：复古等宽终端（反白标题条 + 硬朗分格条）。
  - `bongocat`：顶部极窄自适应信息栏 + 下方完整展示用户传入的 BongoCat / 自定义壁纸（`--bg-image`），不裁剪猫耳。
- **借鉴 `rainy75v2-tft` 的协议层**
  - 按 [xixiaotiam1219-lab/rainy75v2-tft](https://github.com/xixiaotiam1219-lab/rainy75v2-tft) 公开的 `docs/protocol.md` 实现了 `BE 1A` / `BE E4` 帧、`SUM16` 校验、`OP 11`、`OP 22/24` 以及 `OP 28` 临时封面（48×48 / 64×64 64色 6-bit 索引，带 CRC32）。
  - 本项目**不包含**原厂固件 `.bin` 或第三方 BongoCat 图片，不提供公开的一键刷机工具。开发者单台 IPS 实验见下文。

## 快速开始

```powershell
# 1. 安装基础依赖（USB HID 为可选，仅真机通信时需要）
pip install -r requirements.txt

# 2. 采集一次当前电脑状态并打印 JSON
$env:PYTHONPATH = "src"
python -m rainy75v2_monitor once

# 3. 导出指定主题的 320×172 实时预览图
python -m rainy75v2_monitor preview --out preview.png --html preview.html
python -m rainy75v2_monitor preview --theme paper --out paper.png
python -m rainy75v2_monitor preview --theme terminal --out terminal.png
python -m rainy75v2_monitor preview --theme bongocat --bg-image path\to\bongocat.png --out cat.png

# 4. 一键生成 5 套主题 双列 对比图
python -m rainy75v2_monitor preview --all-themes --demo-mood busy --bg-image path\to\bongocat.png --out compare.png --html compare.html
```

## 冰蓝小屏的读数

默认预览为 320×172 原生像素，使用随包附带的 Quicksand 字体。按键状态仅在生效时显示。未取得的传感器、电量、连接模式显示「—」，0% 不点亮占用环。达到 85°C 时，只改变对应温度数字的颜色；这不是硬件报警阈值。GHz 是系统报告的当前频率，部分 Windows 驱动只返回标称频率。显存仅取同一块 GPU 的传感器，不用另一块卡补数；容量以 1024 为换算基数。

```powershell
# 一次真实采样：只显示当前点，不虚构历史
python -m rainy75v2_monitor preview --out live.png

# 按默认约 5 秒采样一次，13 次真实采样覆盖约一分钟
python -m rainy75v2_monitor preview --samples 13 --out history.png

# 固定演示输入与示例曲线；这些数值不是你的硬件读数
python -m rainy75v2_monitor preview --demo-mood busy --out demo.png
```

以上预览只读取 PC 信息、写本地图片，不连接键盘、不发送 HID 指令；预览图与 IPS 原生绘制是分别验证的路径。左上角云雨图形是主题内绘制的近似图形，不是官方标识文件。

## 运行测试

```powershell
pytest
```

## 许可与致谢

- 自有源码按 [MIT License](LICENSE) 开源。
- 协议规范参考自 `xixiaotiam1219-lab/rainy75v2-tft`（MIT），详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 [DISCLAIMER.md](DISCLAIMER.md)。


## 实机传感器补全（Windows）

### 键盘电池

```powershell
python -m rainy75v2_monitor once --keyboard
python -m rainy75v2_monitor preview --keyboard --out live-keyboard.png
```

该选项等待最多 7 秒接收 Rainy75 V2 原厂主动上报的电量帧。Windows 使用仅允许读取的 HID 句柄，严格匹配 VID 36B0、PID 3075（USB 线）或 3071（2.4G 接收器）、FF60:0061、257 字节输入/输出长度；**不发送任何 USB 命令**，不依赖自定义固件，也不记录键码。连接标识表示实际收到该状态包的 USB 或接收器通路，并不探测其他蓝牙设备。若键盘没有上报、休眠、接口忙或蓝牙模式不适用，则保持未知；不会猜测电量。参考 [BatteryHub #1126](https://github.com/ferloom/Wireless-Device-Battery-Monitor/issues/1126) 的公开实测协议记录与 [#1246](https://github.com/ferloom/Wireless-Device-Battery-Monitor/issues/1246) 的主动上报行为；本项目独立实现解析和 Win32 只读监听。社区 OP11 是定制固件的扩展，不用于普通预览。

### CPU 封装温度与功率（不运行 Web Server）

Windows 的 psutil 本身不能采集可靠的 CPU 封装温度/功耗。推荐下载 [LibreHardwareMonitor 官方发布](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/tag/v0.9.6) 中的 **LibreHardwareMonitor.zip**（非 .NET 10 版本），解压到一个目录；脚本使用其中的 LibreHardwareMonitorLib.dll。如果 CPU 温度与功耗仍不可用，可能还需要 [官方 PawnIO](https://github.com/namazso/PawnIO.Setup/releases/tag/2.2.0) 驱动与管理员权限。驱动安装涉及系统变更，请自行确认后操作；本程序不会下载/安装驱动、自动提权或修改 Windows 防火墙。

在项目根目录打开 PowerShell（必要时由你自行以管理员身份打开）：

```powershell
# 只采集 30 秒做验证；不启动网络服务
.\src\rainy75v2_monitor\collectors\read_lhm_cpu.ps1 -LibraryPath 'C:\path\to\LibreHardwareMonitorLib.dll' -DurationSec 30
# 若需要常驻采集，取消 -DurationSec 30，Ctrl+C 停止。
```

另开普通权限终端，执行一次或预览：

```powershell
$env:PYTHONPATH = 'src'
python -m rainy75v2_monitor once --no-lhm --keyboard
python -m rainy75v2_monitor preview --no-lhm --keyboard --out live.png
```

CPU 桥只开启官方库 CPU 采集，读封装温度与功率，不把主板/ACPI/机壳温度冒充 CPU 温度，不写设备配置。默认约每五秒更新一次本地 JSON（可显式指定 -IntervalSec 1–8）（默认 `%LOCALAPPDATA%\Rainy75V2Monitor\cpu-sensors.json`）；CLI 仅接受十秒以内的有效读数，关闭后旧数据会自然变为未知。如已有启用的 LHM HTTP 接口则仍可读取，优先采用其读数。注意 LHM v0.9.6 的官方 HTTP 服务器会在绑定地址无法匹配本机网卡时回退全接口监听，因此不要为了本工具开启 HTTP 服务。本文推荐的本地桥不使用网络。HWiNFO 免费版 Shared Memory 有 12 小时限制，不作为默认依赖。


### 本机实测记录

Windows / Intel Core Ultra 9 285H（2026-12-25）：LibreHardwareMonitor 0.9.6 + 经 Authenticode 验证的 PawnIO 2.2.0，官方 CPU-only 桥在管理员 PowerShell 中可读真实 CPU Package 温度和功率（实测 57°C、11.8 W）。安装驱动以后普通权限进程仍可能没有硬件读取权限；若读数未知，不要修改系统安全策略，改由管理员手动启动 CPU 桥。预览终端本身不需要管理员权限。键盘 36B0:3075 原厂 USB 线连接实测被动接收 100% 电量；NVIDIA 显存、温度、功率等同时可采集。本次测试并没有将预览图片写入真实屏幕。

在本机已准备官方 LHM 的情况下，管理员 PowerShell 中可直接运行：

```powershell
.\src\rainy75v2_monitor\collectors\read_lhm_cpu.ps1 -LibraryPath (Join-Path $env:LOCALAPPDATA 'Rainy75V2Monitor\tools\LibreHardwareMonitor-0.9.6\app\LibreHardwareMonitorLib.dll')
```

不添加开机启动项，也不开启 HTTP 服务；结束采集请按 Ctrl+C。


### 可选：复用已运行的 HWiNFO（Gadget 注册表）

如果已经在使用 HWiNFO，可在 **Sensors → Configure Sensors（齿轮）→ HWiNFO Gadget** 中启用 **Enable reporting to Gadget**，并只为实际需要的传感器勾选 **Report value in Gadget**。最低配置是两项 CPU 读数：

- CPU [#0] 的封装温度 CPU Package（°C；AMD 可选择 CPU (Tctl/Tdie)）
- CPU [#0] 的 CPU Package Power（W）

不要选用 CPU Core Max、主板温度或单个 CPU 核心功耗代替封装读数。若希望减少重复的 NVIDIA-SMI 子进程，可追加同一 NVIDIA 独显的 GPU Core Load（%）、GPU Temperature（°C）、GPU Power（W）、Dedicated GPU Memory Usage / GPU D3D Memory Dedicated 或 GPU Memory Allocated（MB/GB，而非百分比）。显存总容量如未提供，将在唯一匹配显卡名成功后通过 NVIDIA-SMI 查询一次并在本次运行缓存；若还缺动态项，仍需 NVIDIA-SMI 补充。不能把核显数据或另一块独显拼进来。CPU 的 Total CPU Usage（%）及 Average Effective Clock（MHz）可选；后者是有效时钟，包含休眠/空闲影响，与 psutil 系统报告频率不一定一致。没有启用这些项就继续采用 psutil，无需为统一来源强行启用。RAM 和网络仍使用 psutil，键盘仍被动读取原厂报告。

```powershell
$env:PYTHONPATH = 'src'
python -m rainy75v2_monitor once --hwinfo-gadget --no-lhm --keyboard
python -m rainy75v2_monitor preview --hwinfo-gadget --no-lhm --keyboard --out live.png
```

此选项只读取当前用户的 `HKCU\Software\HWiNFO64\VSB`，不改变 HWiNFO 设置，不调用 Shared Memory 接口、不启动 Web 服务、不需要额外驱动或独立桥接程序。HWiNFO 自身需要正在刷新传感器；运行用户必须与本工具相同。Gadget 是 HWiNFO 的正常输出功能（[维护者说明](https://www.hwinfo.com/forum/threads/missing-vsb-folder-in-registry.8899/)），并非通过绕过 Shared Memory 的免费版限制。数值的注册表索引可能变化，所以程序每次依据 CPU/GPU 设备分组、Label 和单位解析，不固定索引。若发布进程退出、注册表数据早于当前发布进程、数据过期（15 秒）或缺少正确传感器，则退回 LHM/psutil/nvidia-smi；不使用长期残留数据。HWiNFO 只在数值变化时更新注册表；完全稳定超过 15 秒也可能触发保守回退。未做持续 12 小时以上实机验证。

本机短测（CPU Package 温度/功耗及 NVIDIA GPU Power 已配置）：Gadget 完整读取（含进程与时效检查）12/12 次成功，中位约 1.7 ms；psutil 约 14.7 ms；NVIDIA-SMI 每次启动子进程约 57–62 ms，静态显存容量缓存约 0.03 ms。若 Gadget 覆盖全部所需 GPU 动态字段，可免去逐样本子进程；不过 Gadget 会增加 HWiNFO 自身的注册表更新，未隔离测量其额外 CPU/disk 成本，不能把此单次延迟直接等同于整机省电或总体负载改善。


## 5 秒采样与屏幕输出边界

默认采样间隔为 5 秒。`once` 及不带 `--samples` 的预览仍然只采一帧；需要最近一分钟真实曲线时：

```powershell
python -m rainy75v2_monitor preview --hwinfo-gadget --no-lhm --samples 13 --keyboard --out history.png
```

前后 13 次采集约跨越 60 秒。历史保存真实单调时钟、仅保留最近 60 秒窗口；不足时显示局部，不补虚假数据。`--interval` 仍可显式覆盖。键盘电量只额外被动等待一次（最长 7 秒），不会打断 5 秒的 CPU/GPU 采样间隔；HWiNFO 本身刷新设置不由本工具控制。

当前项目只生成 320×172 RGB 预览图，还没有在 stock Rainy75 V2 上验证可连续发送全屏像素的 API。参考社区协议，OP28 是小尺寸临时封面（48/64px），不能当作全屏帧。传统素材上传不仅不能保证 5 秒连续刷新，还可能暂停合成及写入键盘内部存储，不宜用来直接刷新实时监控。下一步应先确认支持的固件及可逆、无持久写入的完整画面显示方案；未经同意不会发送 HID 写屏指令、修改固件或刷机。

原厂显示接口与社区 IPS 的只读调查、兼容固件哈希、带宽计算以及后续安全验证步骤见 [docs/display-research.md](docs/display-research.md)。


## Offline telemetry candidate (not a public hardware sender)

`telemetry` prints one JSON record per sample with `offline: true`,
`device_output: false`, the 56-byte R75M body and proposed padded BE1A
envelope in hex. OP31/ID1 is a candidate for model tests, **not a command
authorized for a physical keyboard**. The command exposes no HID transport
or keyboard access; live host sensor readings are optional.

```powershell
$env:PYTHONPATH = "src"
# Deterministic metric demo (session nonce and monotonic time vary).
python -m rainy75v2_monitor telemetry --dry-run --demo-mood busy
# Actual PC-only readings, default 5 seconds per sample; no device writes.
python -m rainy75v2_monitor telemetry --dry-run --hwinfo-gadget --no-lhm --samples 3
```

Missing readings have clear validity bits rather than fabricated zero values.
The payload carries a nonzero session nonce, modulo-65536 sequence,
modulo-2^32 monotonic milliseconds, and CRC-16/CCITT-FALSE. All numeric
fields are range checked; inconsistent known used/total capacity pairs are
invalidated. The bytes are offline fixtures only, and the real stock/modified
firmware capability, acknowledgments, and physical transport are not enabled.

### IPS monitor (experimental single-device validation)

The independent V3 monitor and its ARM tests are described in [V3 source/model](firmware/ips-monitor-standalone-v3/README.md). A staged single-device experiment measured 1024 KiB and family 0x0D, then installed and fully verified the V3 IPS image. Its original main 0.89 and receiver were not changed. See [hardware validation](docs/v3-hardware-validation.md) for the exact model SHA, ACK evidence, corrected host polling, and remaining compatibility limits. This is not a broadly supported firmware release: the owner confirmed the live panel visually on one developer unit; long-duration operation and other units have not been accepted, and exact bootloader erase bounds are not independently proven for this device.

The normal CLI remains dry-run/preview only. The separate experimental Windows wired runtime (python -m rainy75v2_monitor.v3_runtime --help) is opt-in and defaults to no-device dry-run. Live operation requires an independently verified installed V3 image, original main 0.89, a selected unique wired HID interface, exact matching capability and an explicit operator assertion. This runtime cannot independently prove the installed firmware hash, does not flash firmware, and its generic public backend has been tested with simulated devices only. The developer-unit run used the same validated serial algorithm with a private device-bound adapter. No arbitrary HID command, automatic re-entry, firmware updater or autostart is supplied. [IPS-only preflight](docs/ips-preflight.md), [offline host transport](docs/monitor-transport.md), and the older [V2 preservation experiment](docs/native-modes-preservation.md) document the earlier model stages. V2 4D53 was unstable in the actual test; older 4D52 is superseded. The current candidate is V3 4D54 only. No automatic flash, vendor BIN, reconstructed image, private hardware log, build delta, or original device artwork is distributed.

## Community references and roadmap

- [rainy75v2-tft](https://github.com/xixiaotiam1219-lab/rainy75v2-tft): protocol documentation and native IPS extension patterns (MIT source).
- [rainy75v2-bongocat-screen](https://github.com/Toooooooday/rainy75v2-bongocat-screen) and [rainy75v2-screen](https://github.com/AZ174/rainy75v2-screen): reference implementations for typing companions, capacity-query/install workflows and reversible recovery. Their artwork and vendor images are not part of this repository. The full AZ174 menu uses a modified main firmware; this project does not.
- Experimental source-only V4: the original BongoCat full scene (seven original weather scenes and HUD) coexists with [two minimal ice-blue dashboard build variants](docs/minimal-dashboard.md) in an offline ARM model without changing the main controller. D graphic bars are the provisional default; C graphic rings are a separate compile-time alternative. See [experimental V4 original cat/model](firmware/ips-monitor-original-cat-v4/README.md). Neither is hardware-validated or enabled in the V3 physical runtime. No original art is bundled; real-device V3 remains unchanged.
- [Lightweight desktop GUI](docs/desktop-gui.md): run `python -m rainy75v2_monitor.gui` (or installed `rainy75v2-gui`). Starts idle without device probes; includes PC-only preview, synthetic demo, exact offline C/D graphic model previews, explicit verified V3 monitor controls, optional tray/login startup **off by default**. It cannot flash or run V4 on the physical keyboard.

### Portable Windows control center

The experimental Windows x64 package and source rebuild instructions are in [docs/portable.md](docs/portable.md). The application launches idle by default and does not include device firmware or proprietary artwork.

The [V4 offline preflight](firmware/ips-monitor-original-cat-v4/preflight/README.md) independently reconstructs the exact D technical placeholder and assets, verifies known offline model behavior, and documents the remaining physical storage/ownership gate. No V4 physical activation is approved.

A separate [4D57 storage/owner experiment](firmware/ips-monitor-original-cat-v4/storage-experiment/README.md) adds offline-tested CAT/S1 transaction gating and a read-only owner-status model, without modifying the known 4D56 source or opening a physical gate. Do not apply it to the deployed V3. The [separate V4 native page correction](firmware/ips-monitor-original-cat-v4/native-page-gap/README.md) covers BE17 in both 4D56-D and the combined 4D57 storage model.

The separate [native screen recovery and BE17 monitor-ownership regression note](docs/v3-native-screen-recovery.md) explains an observed recovered screen issue and the independently verified native page-transition defect. The historical physical V3 remains unchanged.

Future physical validation is explicitly staged in [V4 physical acceptance](docs/v4-physical-acceptance.md); the offline model does not grant permission to flash, install cat assets, or start 4D57 monitoring.

Host tools for the combined 4D57 candidate are deliberately [offline monitor/owner simulation](docs/4d57-host-offline.md) and [executable CAT/S1 installer dry-run](firmware/ips-monitor-original-cat-v4/storage-experiment/installer-dryrun/README.md) only; they cannot activate a real provider.
