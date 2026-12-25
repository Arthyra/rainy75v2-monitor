# Windows 传感器与预览使用指南

[English README](../README.md) · [中文 README](../README.zh-CN.md)

本页描述 PC 端只读采集和预览。命令从仓库根目录运行，不会刷写、上传壁纸或启动真实 V4 监控。实验性固件的状态见 [4D5A 实机验收](4d5a-handoff.md)。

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

## 预览与历史

```powershell
python -m pip install -e ".[dev]"
python -m rainy75v2_monitor preview --hwinfo-gadget --no-lhm --samples 13 --out history.png
python -m rainy75v2_monitor preview --all-themes --demo-mood busy --out compare.png
```

默认目标采样周期 5 秒；13 次真实采集横跨约一分钟。曲线只使用真实采样，未取得的指标显示未知、不伪装为零。五款主题是 PC 端 320×172 预览，不等同于已部署的原生屏幕美术。BongoCat 预览要求用户自备合法图片；真实 V4 原版猫另需匹配的私有素材。

正常使用无需启用不必要的驱动、Web 服务或全局键盘钩子。真实物理监控的 4D5A 验收与局限见 [实机记录](4d5a-handoff.md)。
