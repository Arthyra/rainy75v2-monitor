# Rainy75 V2 实时全屏显示可行性研究

调查日期：2026-12-25。仅阅读本机已安装 WOBHub 资源、公开社区源代码与说明；没有连接或执行 WOBHub、没有向 HID 发送任何 output/feature 报文、没有重启、写屏、上传素材或刷机，也没有安装工具。

## 结论

- **原厂目前已知的 320×172 RGB565 接口是写入壁纸文件，不是 RAM 实时画面通道。** 在本机 WOBHub 2.0.15 中，没有找到可将整帧直接提交给 LCD DMA 而不经过文件保存的受支持方法。这是对已检查应用路径的判断，不证明芯片内部绝对不存在未公开功能。
- **不能采用每五秒覆盖一个 BIN/GIF 壁纸槽位的方案。** 除了可能写入素材 Flash、显示下载状态，还需要目录/覆盖确认、处理传输失败、持久文件的生命周期；即使吞吐量足够也不符合长期监控需求。
- **建议优先研究社区开源 IPS 屏幕补丁的屏内 telemetry 模式**：PC 每五秒发送紧凑的监控读数，屏幕利用现有原厂帧缓冲/GUI worker 更新数字、仪表、曲线；不反复写素材或设置。尽可能只更改屏幕控制 MCU，不改键盘主控/接收器；必须先验证主控兼容透传路径。
- 目前项目的采集/渲染已完成真实 5 秒采样导出，**尚未实现真实屏幕输出**。社区扩展也没有现成的完整 PC 监控页面可直接调用。

## 一、本机原厂软件的确切静态证据

原厂公开入口：[WOBHub](https://www.wobwxe.com/)；[Rainy75 V2 官方产品介绍](https://www.wobkey.com/pages/rainy75-v2-showcase)。产品介绍的 LCD 宣传范围为照片/GIF，RGB 灯效另有实时同步。

本机已安装 WOBHub 文件版本 **2.0.15**（Electron；本地 EXE 的 Authenticode 状态为 NotSigned，本次未运行，不能把版本元数据当做签名保证）。检查其安装目录的 `resources/app.asar`：

- 文件 SHA-256：`42db873dc4d92c76fc6093069a67ed19274fb1f65aeb90403d73636607601c1a`
- `device-config.js`：Rainy75 V2 USB 36B0:3075、接收器 36B0:3071、独立 IPS 更新目标 36B0:3078。该映射只识别型号/路径，不代表设备实际固件版本。
- `app/webhid.html` 内模块 `src/devices/rainyrt/screen/ipsProtocol.ts`：宽320、高172、BIN须110080字节、DATA分块232字节。该模块校验固定素材名为 S1…S4 的 BIN/GIF 文件，支持 begin/data/end/abort/info/list/remove 类操作。函数 `ipsBegin` 包含素材长度、CRC16、允许回收目标文件的标志。
- 实际使用的 Next.js 静态模块 `app/_next/static/chunks/5661-82b4441f2c77cc5e.js`：`uploadIps`、`readIpsSlots`、`deleteIpsSlot`、`screenTask` 等处理文件目录、USB连接、覆盖/删除确认、上传进度、校验及错误；额外 query=0 用于上传前状态/空间检查，而非画面直送。RGB565 生成将 320×172 RGBA 转为 110080 字节，作为 BIN 素材上传。该模块的 LCD 上传任务与其他通信操作互斥。
- `app/_next/static/chunks/3696.4c42bf16171a1ba9.js` 涉及 LCD 壁纸选择、编辑、上传及确认，按目标槽调用上述方法；`app/_next/static/chunks/1249.8320abf3ec83caaa.js` 的界面文案明确包括准备屏幕存储、确认上传、写入失败、空间不足及删除素材。
- 不要混淆“实时 RGB565”：5661... 模块限制实时灯效路径为 **164 字节**（82 个 LED 各2字节），而 LCD 文件是110080字节。检查到的 GIF Live / 静态图片实时颜色取样也对应 LED 灯效，不是 LCD 主机流。

这里记录文件标识、功能及事实，不复制原厂专有源码或固件到本项目。允许在真实设备版本与用户授权确认后进一步查证；本次静态研究已经足以否定“把原厂已知壁纸上传当作 RAM 全屏 API”的假设。

## 二、固件版本与用户机器状态

社区项目固定调查提交：[`7db1f7362571c4c79214d73d11b5dbff317eeb5d`](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/tree/7db1f7362571c4c79214d73d11b5dbff317eeb5d)，详见 [兼容性](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/docs/compatibility.md)、[构建](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/docs/build.md)、[主控 profile](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/tools/main_profiles.py)。

键盘主控和屏幕控制器是两颗不同 MCU（社区开发机上分别为 CH585 与 AT32F435）。当前主控和 IPS 的实际固件未读取。此前在这台 Windows 机器 USB 36B0:3075 实测只读电量成功，**本轮只读 PnP 枚举时没有发现 VID36B0 的在线设备**；不能据此判断当前是否装有自定义固件、芯片容量或板卡批次。

只对本机 WOBHub 已安装的官方升级包进行哈希读取，没有提取、执行或写入二进制。ASAR 中这五个版本目录的 `ips.bin` 均为502925字节，SHA-256 同为：

`32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41`

目录：`20261105-2`、`20261109-2`、`20261113-1`、`20261124-1`、`20261211-1beta2`（均位于 `app/firmware/rainy75v2/`）。这个 SHA 精确命中社区原厂 IPS 0x0002 的受支持输入，说明已取得匹配的**官方恢复输入材料**，不证明已装固件或芯片型号。

| WOBHub 主控包 | 大小 | SHA-256 | 社区匹配 |
|---|---:|---|---|
| 20261113-1 | 284492 | 31a9eb80752c1f8c94951dd6e2e6776eeb216f47ba58919ca36f6e6d26f0e476 | 官方 0.64 |
| 20261124-1 | 293008 | c9ecade81300d083e3a067498e67401dd323668b76c26450ad23f758394ccbd4 | 官方 0.71 |
| 20261211-1beta2 | 307628 | 15fa7d4e7e54bd989150b8520ec43a73c3fd92bd2ce337c80c4927abecd3bb05 | 未匹配现有社区 profile |

升级包不是用户键盘的 Flash 备份；它不包含用户设置和实际外置素材库。若真实设备装着其他批次或未知主控，不应套用上述恢复镜像，更不能跳过哈希或容量检查。

## 三、社区的实时路径与其限制

[社区通信协议](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/docs/protocol.md) 明确区分官方文件上传与社区扩展。在支持扩展的 IPS 固件上：

- OP28 支持临时封面：48×48 64色6bit索引 1856B、64×64 3200B或8192B。临时数据放 RAM，无素材文件或下载提示，**不是 320×172 全屏通道**。
- OP30 是音量状态更新，数据仅6B，屏幕本地绘制，待 GUI 和 LCD DMA 合适时发布，不读写字库与素材文件。已公开的开发机验证保留主控、素材与动画不变。
- [验证记录](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/docs/validation.md) 记录了 1024KiB AT32F435 +4MiB 外置 Flash 的单台样机以及真实歌词提交约152–432ms（中位245ms）的历史验证，不是任意固件或实时全屏性能保证。
- [社区主控机器码模型](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/tools/test_main_model.py) 对匹配版本模拟了 USB dispatcher 与 UART 转发 OP0/11/24；[0.71主控补丁](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/firmware/main/clock_bridge_071.c) 非校时处理回调原厂 IPS handler。该实现说明 **IPS-only 模式值得优先验证**；但模型包含已有主控补丁且未测试新 telemetry OP，尚不能断言未经修改的任何原厂主控都会正确透传新命令；本机 0.89 的后续离线证据见下文。

版本限制：匹配 IPS 0x0002 与芯片/容量条件是必要条件；歌词版的1024KiB限制来自社区代码布局。不能因为本机升级包 SHA 相同就跳过设备确认。已有只读电量通路可在 USB 本体或接收器上工作，但 PC→LCD 社区命令目前仍以 USB 直连为前提，2.4G/BLE 显示没有实现或验证。

## 四、两种实时方案的带宽与画质

当前真实 Python renderer 的 approved busy 样例离线转换为 RGB565 LE：320×172、110080字节，SHA-256 为 `7502b0346574bd8ff5d6b5791fa37cdbca7b5df3c651e3a57bae37bd32e335c1`。使用现有官方232字节分块，离线计算475个 DATA 包、末包112字节。仅用于衡量数据量，没有构造并发送设备帧。

| 方案 | 每5秒数据量与执行 | 判断 |
|---|---|---|
| PC整帧 RAW | 110080B；22016B/s；按232B分块至少475 DATA + BEGIN/END，95.4个报文/秒，不含应答/查询/重试 | USB峰值带宽不是唯一限制，内部串口、处理、DMA和单报文确认也可能是瓶颈。更无法在原厂文件通道承诺无Flash写入。 |
| 社区屏内状态绘制 | 目标32–64B左右当前快照，比整帧小三个数量级；13点历史环以单调时间推进、处理空值；1次报告即可容纳状态快照 | 更适于5秒更新，绘画在MCU侧，不需要每帧素材写入。只是待实现的工程设计，不存在已验证的新命令。 |

以原厂上传路径每5秒执行一次约17280次上传/日（不是测定的Flash擦写次数），而屏内方案应严格确保正常刷新零Flash写入。可断线时保留原厂状态、将PC监控指标标为未知，按实际时间清除历史；CPU/GPU高温等逻辑保持目前批准的界面语义。

美术保真：Quicksand 700/620 已随项目许可携带。屏幕端不需要移植完整字体引擎；可在构建阶段将需要的拉丁字母、数字、单位、符号与破折号按目前字号栅格化为紧凑抗锯齿 alpha 字形图集，并保留回退字形。仪表底色、线条与圆环用几何绘制或小图标，趋势图使用13点数据。预生成字形/图标只需在屏幕固件容量许可的情况下打包一次；最终需在实际RGB565/屏幕抗锯齿条件下对照320×172批准图，不盲目追求当前PC渲染的逐像素等同。优先复用屏幕现有 framebuffer；避免额外新建110080B全屏缓存，更不盲目在512KiB或其他版本上假设空闲RAM。

## 五、推荐后续步骤（均需按设备风险分阶段获得授权）

1. 确认用户有线连接键盘，使用原厂正常配置界面仅查看/记录实际主控与屏幕固件版本、IPS屏幕型号；**不点击更新、恢复、删除或上传**。如需读取设备状态命令，再明确征求授权。设备实际版本/芯片内外置容量未确认前不做固件升级。
2. 离线准备匹配的官方恢复文件、SHA和工具链；检查用户自定义键位/灯效/壁纸备份与恢复方式。若正常只读查询无法取得芯片/容量，说明限制和风险后再决策，不能为识别盲刷。社区 [恢复文档](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/docs/recovery.md) 的构建恢复镜像不是整片备份。
3. 优先以匹配的官方主控输入在离线模型里验证完整路径（原厂 USB dispatcher、主控串口透传、IPS能力探测及反馈、未知版本拒绝），不分配/使用尚未确认的新指令编号。然后只在定制 IPS 代码离线实现仪表页，验证内存边界、GUI-DMA所有权、校验与超时、连续5秒更新、断线、失败恢复、原厂按键/电量/动画不退化。
4. PC侧连接5秒采样器与屏幕端消息语义，可先用模拟端验证真数值、源切换、缺失值、13点曲线、失败无重试风暴。只有设备版本/回滚材料/测试均确证并经用户同意后，才考虑受支持IPS升级和真机一次有线联调；优先不改主控及接收器。没有确切透传证据就停在离线测试或向维护者查证。

可选：若用户明确更希望保留 stock 固件且不考虑定制 IPS，则仅在另获许可后用既有官方软件正常界面进行一次可逆壁纸上传观察，需先选择可丢弃/已备份槽位、明确它是一次素材写入，并仅在现有合法捕获设施可用时观察 USB 流量。本次不抓包、不安装抓包驱动；单次正常上传仍无法证明存在 RAM-only 全屏协议。

## 当前验证和开放问题

- 原厂安装资源已静态核对，RGB565 的尺寸、转换、分块已离线验证。
- 本机 Windows 没有可用 clang/LLD 或 Unicorn 环境，未安装工具；后续已在独立云端环境完成原厂主控机器码转发验证（见后文），没有构建社区定制固件。
- 设备当前不在 USB 枚举中；未读取实际版本、未验证物理设备上的新指令透传、未写存储、未显示任何真实监控页。
- 上述研究不改变目前的采集和渲染路径；`preview --samples 13` 仍只是安全本地预览。



## 补查：用户报告主控 v0.89

用户已经给出 0.89，不再要求重复提供主控版本。在本机 WOBHub 2.0.15 的 `1249.8320abf3ec83caaa.js` 中，官方版本日志 key 4319 明确把 20261211-1beta2 与主控 **0.89**、接收器 **0.67**、屏幕 **0.02（未改变）** 对应起来。这与前面读出的五份 IPS 文件相同 SHA 相吻合。官方升级包中已有 v0.89 主控原始镜像以及精确匹配社区 0x0002 输入的 IPS 原始镜像，可以作为未来离线分析与恢复材料；不等同于当前设备的实际读回，亦不是个人 Flash/配置备份。不需要下载其他未知镜像。

社区当前 main 分支仍为 `7db1f7362571c4c79214d73d11b5dbff317eeb5d`（2026-12-03），最近正式发布为 [v0.2.0-alpha.11](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/releases/tag/v0.2.0-alpha.11)。另一个公开分支 `feat/bongocat-clear-keymap` 与 main 的 `tools/main_profiles.py` 内容 SHA 完全相同（01632e7126ef7a93b7976313fd6d0cabf98995cf），只列 0.63-beta1、0.64、0.71；未包含本机 0.89 原始镜像哈希。GitHub issue/PR 搜索 `"0.89"` 及 issue 搜索 `"20261211"` 均未找到对应记录。截至本次调查，未发现公开完整 0.89 主控适配。

### 最小离线兼容性验证

0.89 尚未列入社区 profile 并不表示它一定不能透传 IPS 命令；主控补丁主要服务于时钟校准，我们可优先保留用户的 0.89 系统。

使用本机 WOBHub 中 0.71 和 0.89 的原始主控包，仅在 Python 内存做字节比对，未导出/执行固件：公开 0.71 profile 的原厂 IPS handler 入口前16字节在 0.89 中有唯一完全匹配；在该入口周围 160B 内按2B步进比较24B窗口，42个唯一窗口一致迁移到同一个候选位置，提示两者存在结构相同的原厂例程。然而入口32B已不能完全匹配，0.71 USB调用点也不是完全一致字节序列。因此这是有希望的静态证据，**不是**0.89 已正确透传拟议 telemetry 命令的证明，更不是新补丁的可用地址证明。

当前 Windows 工具检查：无 Unicorn、Capstone、Clang/LLD；现有 objdump 未列出 RISC-V 支持。未安装工具或运行任何二进制。若要继续离线验证，最低门槛是提供支持 RV32 的 Unicorn 或等价解析/模拟环境，并基于本机已取得的已校验0.89原厂内容定位实际 USB dispatcher、IPS handler 和原有串口队列；首先回归社区已验证的已有转发路径（模型覆盖OP0/11/24），再验证选定的新 telemetry 消息能到达 IPS 且ACK可返回。通过后仅意味着有依据开展 IPS-only 模型与刷机前评审，不意味着物理设备已验证。

**不降级、不修改主控或接收器。** 下一实际信息只需确认用户屏幕模块的版本（IPS 是否确为0.02）及其兼容硬件/容量；可在 USB 连回且用户允许的原厂版本查看页获取，或者用户提供原厂界面上屏幕版本显示。当前 PnP 仍未枚举出 VID36B0，所以没有实际查询、没有进入升级模式。若屏幕版本或者容量无法安全确定，则保留离线原型，不能据升级包版本猜测设备状态。


### 云端真实原厂机器码转发验证（已通过）

云端独立临时环境仅安装 Unicorn 2.1.4、Capstone 5.0.9。官方 0.89 [主控包](https://www.wobwxe.com/firmware/rainy75v2/20261211-1beta2/main-core.bin) 与 0.71 [对照主控包](https://www.wobwxe.com/firmware/rainy75v2/20261124-1/main-core.bin) 下载后 SHA 均与上述本机升级包完全匹配，两个输入都是未改动的原厂镜像。

从原始 reset 执行真实 CRT RAM 初始化，定位实际 0.89 USB dispatcher、原厂 IPS handler、发送队列和 UART worker，模拟有限硬件初始化、tick、WCH 厂商指令及屏幕存在/串口 gate（与社区公开模型同类前提）。原厂代码在模型中执行；没有生成打补丁或可刷写镜像。

两版各 8 项通过，共 **16/16**：

- 标准控制路由 OP0/11/24；
- 社区现有操作编号 OP28/30 的合成负载；
- 未分配的实验候选编号（仅路由测试）32B、64B 合成负载；
- 屏幕不存在的边界试验。

14 项已配置屏幕存在的试验中，真正执行的原厂 dispatcher 均进入 IPS handler，实际复制的队列内容与输入字节序列相同、pending=1；执行原厂 UART worker 后，模拟 UART 写入的全部字节与输入逐字节一致，最大测试帧75B。2 项屏幕不存在时实际 worker 未发送任何 UART 字节。这里只验证发送/无屏幕停止，不分配新操作号，也没有实现 IPS 监控命令。物理 USB/串口时序、实际 IPS 解码与返回 ACK 尚未验证，不能省略未来 ACK/错误/断线测试。

结论更新：**在模拟的已连接屏幕条件下，原厂 0.89 主控拥有可用的通用 IPS 转发机制。** 优先保留该主控与接收器，下一步独立离线开发/验证 IPS 监控页面，不需要降级主控来获得转发。仍需实际确认 IPS 0.02 与真实屏幕容量，并对设计中的能力握手、返回状态及无效帧处理做模型/实机分阶段测试。

复现脚本 [tools/verify_stock_forwarding.py](../tools/verify_stock_forwarding.py)、[机器可读结果](stock-forwarding-model-2026-12-25.json)。脚本 SHA-256 `ad0fa45395a88fcaeb703a2108631620bed7650bb8703cf4379928f7439b6fed`，结果 SHA-256 `c9e82414d7813d33a7a5eacbd4c63f2b1a653c310ccf0108747d243993d67585`。在独立临时目录运行时，将脚本复制到临时目录，并从上面两个官方 URL 分别下载为 stock089.bin、stock071.bin，安装对应仿真依赖后运行；脚本首先校验输入 SHA，不接受任意固件，不含 USB/HID 调用或输出刷写镜像。原厂二进制不应加入本仓库或对外分发。

### Offline IPS candidate and capacity gate

See [IPS monitor development](ips-monitor-development.md) for the tested 320x172 ARM renderer, PC dry-run, strict and boundary-modeled 0.89 reverse ACK results, current physical-device observations and capacity analysis. The original 0.89 route needs no main patch in the model, but physical transport and the actual 1024KiB IPS capacity remain unverified. Do not flash or enter IAP to obtain this evidence.
