# Rainy75 V2 Monitor

**简体中文** | [English](README.en.md)

为 **WOB 雨75 V2（320×172 IPS 小屏）** 开发的开源实验项目，在同一块屏幕上集成原版 BongoCat、原厂雨云、电子木鱼和 PC 性能监控。键盘主控与接收器保持原厂固件。

> **V4 / 4D5A：2026-12-26，单台键盘四种模式全部通过实机验收。** 这是实验性工程里程碑，不是适用于所有设备的正式固件，也不是可直接刷入的下载包。

## V4 实机进展

| 模式 / 功能 | 验收结果 |
| --- | --- |
| 原版 BongoCat | 实际小屏显示，打字联动正常 |
| 原厂雨云与木鱼 | 两种页面及交互均正常 |
| PC 性能监控 | CPU/GPU 图形条，6 帧实际 DMA 完成并正常退出；进一步优化后 5 帧平均间隔 4.47 秒 |
| 屏幕控制 | Fn+= 从监控切回猫后主机不再抢屏；Fn+- 开关正常 |
| 存储 | 实测剩余 3704 KiB，两份猫素材完整性校验通过，原有 S1.BIN 保留 |

仅修改 IPS 小屏固件，未刷写原厂主控 0.89 和接收器 0.67。完整证据、镜像标识及限制见 [4D5A 实机验收](docs/4d5a-handoff.md)。

**尚未验证：** 其他硬件批次、无线实时监控、长期稳定性、全部重连场景。CPU/GPU 双条目前仅是技术占位界面，并非最终美术设计。

## PC 端能力

- 可选 HWiNFO Gadget、LibreHardwareMonitor 采集，psutil 和 NVIDIA-SMI 补齐；缺失指标保持未知，不伪装为零。
- 支持硬件提供的 CPU/GPU 占用、温度、功耗、内存及网络读数。
- 锁定键状态、被动键盘电量上报；不安装全局键盘钩子，不在 PC 端记录原始按键。
- 五种 320×172 PC 预览主题、最近 60 秒真实历史、默认空闲启动的桌面控制中心。
- V4 原生监控与素材存储保护、串行确认、页面切换及素材完整性校验。

PC 预览不等于固件实机画面。公开 V4 工具和桌面程序不提供一键刷机，也不会自动解锁未完成独立验收的真实设备。

## 体验 PC 工具（Windows PowerShell）

```powershell
python -m pip install -e ".[dev]"
python -m rainy75v2_monitor once
python -m rainy75v2_monitor preview --hwinfo-gadget --no-lhm --out preview.png
python -m rainy75v2_monitor preview --samples 13 --out history.png
python -m rainy75v2_monitor.gui
python -m pytest -q
```

HWiNFO Gadget 适用于已经运行并开启相关传感器上报的 HWiNFO。参见 [Windows 传感器配置与预览指南](docs/sensors-and-preview.md)。这些命令不会安装驱动或修改开机启动。验收时主机回归测试 **252 项 + 56 个子测试**通过；此前存储离线测试 42 项 + 5 个子测试通过。

## 开发文档

- [V4 4D5A 实机证据](docs/4d5a-handoff.md)
- [当前工程交接与安全边界](docs/AGENT-HANDOFF.md)
- [原版 BongoCat 集成](docs/v4-original-cat-reuse.md)
- [屏幕固件源码及历史模型构建](firmware/ips-monitor-original-cat-v4/README.md)
- [桌面控制中心](docs/desktop-gui.md) · [便携包](docs/portable.md)
- [历史 V3 实机验证](docs/v3-hardware-validation.md)

V4 是独立于历史 V3 和 Python 包版本（`0.1.0`）的屏幕固件工程里程碑。后续方向包括提升小屏视觉可读性、统一页面管理、完善可复现的公开验收工具和更广泛的可靠性测试。下载源码不代表可以直接刷机。

## 许可与致谢

自有源码遵循 [MIT License](LICENSE)。参考社区项目：[rainy75v2-tft](https://github.com/xixiaotiam1219-lab/rainy75v2-tft)、[Toooooooday/rainy75v2-bongocat-screen](https://github.com/Toooooooday/rainy75v2-bongocat-screen)、[AZ174/rainy75v2-screen](https://github.com/AZ174/rainy75v2-screen)。原版 BongoCat 程序按上游适用许可复用；第三方美术与厂商固件不在自有 MIT 授权范围内，**仓库不分发**这些内容，也不包含厂商 BIN、私有镜像/差量、设备记录或用户本地猫素材。详见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [免责声明](DISCLAIMER.md)。
