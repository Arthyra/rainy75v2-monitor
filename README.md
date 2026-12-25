# Rainy75 V2 Monitor

**简体中文** | [English](README.en.md)

为 WOB 雨75 V2 **320×172 IPS 小屏**开发的开源实验项目，提供 PC 性能监控与打字联动桌宠。

> **最新里程碑：[V4 / 4D5A](https://github.com/Arthyra/rainy75v2-monitor/tree/v4)**，2026-12-26 单台键盘四种模式通过实机验收。非通用、可直接刷入的正式固件。

## V4 实机进展

- 原版 BongoCat 画面和打字联动正常。
- 保留并验证原厂雨云与电子木鱼。
- 实时 CPU/GPU 监控、正常退出、Fn+= 切回猫及 Fn+- 屏幕开关均正常。优化后短测完成帧平均间隔 4.47 秒。
- 仅修改 IPS 小屏固件，原厂键盘主控和接收器未改。

V4 实验源码和完整证据位于 **[v4 标签](https://github.com/Arthyra/rainy75v2-monitor/tree/v4)** 与 [实验分支](https://github.com/Arthyra/rainy75v2-monitor/tree/experimental/bongocat-v4)。本默认分支保留历史 V3 工程源码，未合入 V4，因此不是 V4 代码本身。

## 从这里开始

- [V4 中文 README](https://github.com/Arthyra/rainy75v2-monitor/blob/v4/README.zh-CN.md) · [V4 English README](https://github.com/Arthyra/rainy75v2-monitor/blob/v4/README.md)
- [4D5A 实机验收](https://github.com/Arthyra/rainy75v2-monitor/blob/v4/docs/4d5a-handoff.md)
- [Windows 传感器与 PC 预览指南](https://github.com/Arthyra/rainy75v2-monitor/blob/v4/docs/sensors-and-preview.md)
- [历史 V3 实机验证](docs/v3-hardware-validation.md)

v4 标签只有工程源码和文档，不包含可刷写二进制或私有猫素材；公开 V4 实机操作仍受独立验收限制。长期稳定性、其他批次、无线监控、全部重连场景未验证。当前监控图形条只是技术占位界面。

## 许可

自有源码按 [MIT License](LICENSE) 开源。社区程序按适用上游许可复用，不分发第三方美术及厂商固件。详见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [免责声明](DISCLAIMER.md)。
