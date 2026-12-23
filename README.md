# rainy75v2-monitor

面向 **WOB Rainy75 V2（320×172 TFT 小屏）** 的开源 PC 性能监控、锁定键状态与动态像素桌宠伴侣原型。

> 状态说明：当前为 `v0.1.0` 原型阶段。**数据采集、情绪联动、320×172 渲染预览和协议编解码均已通过本地单元测试；USB HID 实机写入尚未在真实 Rainy75 V2 键盘上联调。**

## 功能设计

- **硬件性能采集（无 12 小时限制）**
  - 默认优先读取 **LibreHardwareMonitor** 自带的 Remote Web Server（`http://127.0.0.1:8085/data.json`），可拿到 CPU/GPU 占用、**功耗（W）**、温度与内存。
  - 若未开启 LHM，自动降级补齐为 **`psutil`**（CPU/RAM/上下行网速，免管理员）+ **`nvidia-smi`**（N 卡占用/功耗/温度，免管理员）。
- **零钩子键盘辅助状态**
  - Windows 下通过只读 `GetKeyState` 获取 **Caps Lock / Num Lock / Scroll Lock** 状态，不安装全局键盘钩子。
  - 预留 `OP 11` 接口读取键盘自身电量、充电标志与连接模式（USB / 2.4G / BT）。
- **负载联动像素桌宠**
  - 根据负载、温度、功耗（带迟滞防抖）切换 4 档表情与主题色：`CHILL` / `WORK` / `GRIND` / `HOT!`。
- **借鉴 `rainy75v2-tft` 的协议层**
  - 按 [xixiaotiam1219-lab/rainy75v2-tft](https://github.com/xixiaotiam1219-lab/rainy75v2-tft) 公开的 `docs/protocol.md` 实现了 `BE 1A` / `BE E4` 帧、`SUM16` 校验、`OP 11`、`OP 22/24` 以及 `OP 28` 临时封面（48×48 / 64×64 64色 6-bit 索引，带 CRC32）。
  - 本项目**不包含**原厂固件 `.bin`，也不涉及刷机。

## 快速开始

```powershell
# 1. 安装基础依赖（USB HID 为可选，仅真机通信时需要）
pip install -r requirements.txt

# 2. 采集一次当前电脑状态并打印 JSON
$env:PYTHONPATH = "src"
python -m rainy75v2_monitor once

# 3. 导出 320×172 实时预览图和 3× 放大网页看板
python -m rainy75v2_monitor preview --out preview.png --html preview.html

# 4. 离线查看指定情绪状态（无需开启 LHM）
python -m rainy75v2_monitor preview --demo-mood hot --out hot.png --html hot.html
```

## 运行测试

```powershell
pytest
```

## 许可与致谢

- 自有源码按 [MIT License](LICENSE) 开源。
- 协议规范参考自 `xixiaotiam1219-lab/rainy75v2-tft`（MIT），详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 [DISCLAIMER.md](DISCLAIMER.md)。
