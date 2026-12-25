# Agent handoff / 开发交接

**当前有效状态：2026-12-26，V4 / A7-4D5A 四模式实机验收。**
本文件是工程状态与交接说明，不是刷机许可。先核对最新远端分支、实际 HEAD、工作树和 [4D5A 实机记录](4d5a-handoff.md)。旧版本记录留在历史文档及 Git 历史中，不代表现有设备状态。

## 1. 项目目标与边界

- 雨75 V2 的独立 320×172 IPS 小屏：原版 BongoCat、原厂动态雨云、电子木鱼、低负担 PC 性能监控，以及易用 Windows 控制中心。
- **不修改键盘主控（stock 0.89）、接收器（stock 0.67）及默认键位。** 不擅自合并 main、刷屏、上传素材、启动真实监控、设置自启、改驱动或系统。物理动作须由操作者逐项明确授权。
- 最大限度复用成熟社区方案。原版猫保留 AZ174/Toooooooday 的亮色场景、猫脸/手/键盘、天气、动画和布局；不采用要求改主控的完整社区菜单。
- 不分发厂商固件、私有重构镜像、原厂或社区受保护素材、私有设备记录。猫短期键状态仅在小屏易失 RAM，离开时清除；不安装 PC 全局键盘钩子，不记录、持久化或上传原始按键。
- 监控外观仍未定：C 环/D 条及 E/F 场景是技术占位或提案，不是最终美术。当前真实 4D5A 使用 D 双条；用户此前不喜欢密集小字和单色模板背景。先以 320×172 实际尺寸预览讨论新视觉。
- PC 采集目标 5 秒、60 秒真实历史、缺失保持未知而不是零。

## 2. 当前真实状态

| 项目 | 验收及限制 |
| --- | --- |
| IPS 固件 | V4 4D5A，A7/4D5A，540672 B，SHA-256 `5e4b39365e26c3abb6304d4a22687dff31d57f511f20996a12bb375f796f996f`；8721 写入块和 9655 验证块通过，一次激活后正常 USB 返回。主控/接收器未刷写。 |
| 猫素材 | 实测 3704 KiB 剩余，4 KiB 簇，需要 636 KiB。2755 包、双文件完整性及最终目录检查通过；CAT.BIN 626800 B、S1.GIF 12164 B、S1.BIN 110080 B 保留。原厂旧 S1.GIF 获明确替换许可。 |
| 实机页面 | 2026-12-26 操作者确认原版 BongoCat、打字响应、雨云、木鱼及交互均正常。 |
| 实机监控 | 6 帧确认 DMA 并正常 EXIT；后续主机优化 5 帧平均间隔 4.47 s（存在抖动），Fn+= 切回 CAT 后无下一份数据报告或重新进入。操作者确认监控双条与 Fn+- 正常。 |
| 未验证 | 其他硬件批次、长期稳定性、无线实时监控、全部重连与异常恢复场景；不可拿模型结果替代这些验证。 |
| 桌面软件 | compact GUI、PC 预览及传感器、便携构建、V4 私有素材与报告检查已实现；公开 V4 live gate 仍关闭，不自动开启未知设备。物理实验使用本机独立的已验收适配器，非公用一键安装/监控入口。 |

当前 252 项主机测试 + 56 个子测试、此前 42 项存储 dry-run + 5 个子测试通过。完整过程见 [4D5A 实机记录](4d5a-handoff.md)，不是多台设备普遍支持声明。

## 3. 版本化源码与测试

- `src/rainy75v2_monitor/`：采集器、Pillow 预览、V3/V4 主机会话、GUI/portable。当前 V4 主机模块是 `v45a_runtime.py`、`monitor_transport_v45a_serial.py` 和 `v45a_capacity.py`；独立 public physical gate 不可凭假报告开启。
- [V3 历史源与验证](../firmware/ips-monitor-standalone-v3/README.md) 和 [实机记录](v3-hardware-validation.md)：保留回退基线，不把 V3 当当前设备。
- [原版猫固件目录](../firmware/ips-monitor-original-cat-v4/README.md)：基础 4D56 source/model。4D5A 不是直接编译基础目录得到的。按 [4D57 native-switch 指南](../firmware/ips-monitor-original-cat-v4/native-page-gap/README.md)、[4D58 capacity](4d58-handoff.md)、[4D59 quiescence](4d59-handoff.md)、[4D5A integration](4d5a-handoff.md) 逐版本应用对应源码 patch；需精确合法私有 input、原始素材及 LLVM/LLD 19.1.7。不要给任意基线应用末尾 patch。
- [存储 dry-run](../firmware/ips-monitor-original-cat-v4/storage-experiment/installer-dryrun/README.md) 公开入口只模拟，不允许实际设备写入。
- [Windows 传感器和预览](sensors-and-preview.md)、[桌面 GUI](desktop-gui.md)、[Windows 便携打包](portable.md)。

无需键盘的验证：

```sh
python -m pip install -e ".[dev]"
python -m pytest -q
python -m pytest -q firmware/ips-monitor-original-cat-v4/storage-experiment/installer-dryrun
python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario normal --samples 20
python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario fn
python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario storage
```

## 4. 不要重新踩的坑

- 真实 E4 是 stock 0.89 最新 ACK 缓存，不含请求 token；每次序列化并验证鲜度。识别严格有效且零填充的异步 BE/BB 电量通知，继续读取同一次 E4；不得将它误当 ACK 或盲目重发 DATA。
- 原厂 0.02 的 FAT 缓存计数可能未初始化。4D5A 以独立只读 FAT12/16/32 物理扫描补偿，保持 DMA/存储所有权；同一 handle 的容量和确切文件列表必须先验证。END 后确认写回与两份文件 CRC，并保留 S1.BIN；不要把 END 当完整提交证据。
- 第一次素材上传被电量通知打断；第二次 480 秒总时限在第 2309 包后触发。两次均获得单独清理授权并确认 ABORT。第 3 次在新鲜空闲状态和 1200 秒有界时限下实际全部成功。失败后不得自动重刷、恢复或盲目续传；先检查状态。
- owner 0/1/2/3/4 分别是 native/monitor/cat/transition/storage，不等价于具体页面。原厂动画 DMA 正忙也会报告 transition，不能据此猜测用户在猫页面。
- ENTER 只在安全所有权条件下进行；仅在有新鲜、确切的 BUSY/4 拒绝时允许至多两次新请求，其他超时/未知响应不得重试。监控是 RAM-only 5 秒采集，不写壁纸。
- 完整 Windows PnP/location 检查近 2 秒；V4 主机在同一 handle 内将完整检查合并到 4 秒间隔，仍逐次执行基本 HID 身份、boot-node、进程和连续性保护。不要为了更高刷新任意取消这些检查。
- 用户切换 Fn 页面后不发送下一份监控数据、不抢占、不自动重入。

## 5. 下一步

保持 V4 实机里程碑可回退。可讨论统一页面状态机及更好看的显示设计（包括独立复刻雨云/木鱼），但尚未授权重新实现或刷写下一代固件。优先做可独立验证的改动：公开设备验收/恢复流程、可靠跨页与重连验证、便于操作的小型控制工具、视觉方案实际尺寸确认。不把尚未批准的 V5 设计当已完成任务，不因一个主机工具问题再次刷机。

历史文档： [早期 V4 4D57 物理验收计划](v4-physical-acceptance.md)、[历史 V3 屏幕恢复与 BE17](v3-native-screen-recovery.md)、[4D57 主机模拟](4d57-host-offline.md)。其中历史状态不覆盖本页。
