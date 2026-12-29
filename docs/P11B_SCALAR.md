# ILCE-7RM2 4.01　ScalarDaemon 与原厂摄影程序的静态对照

[返回项目主页](../README.zh-CN.md) · [复核方法与证据等级](METHODS.md)

> 公开版保留模块、地址和研究结论。文中提到的原始指令、反编译输出及完整工作表仅用于本地复核。

**结论**　`setSteadyShotStill` 是**设置请求的提交端**。另一条观察者路径把防抖参数变化转换成客户端事件。两条摄影入口共用事件框架，且存在同一静态拍摄模型实现处理两种模型名的证据。尚未证明两个入口在实机中使用同一模型实例。

本次只比较静态照片防抖开关。沿用 [P1.1.a](P11A_STEADYSHOT.md) 的解包树与本地 ARM 工程。下文 S、O、V 分别表示 `libScalarDaemon.so`、`libObj.so`、`viewUnified2.so`，数字使用各库 Ghidra 地址，基址均为 `0x10000`。不同库要按前缀区分。Thumb 指针已去掉最低状态位。

## 1　ScalarDaemon 在架构中负责什么

**已验证**　它在 SDCom 客户端和相机内部模型之间处理双向通信，也管理命令执行、参数状态和事件订阅。

| 方向或阶段 | 可复核行为 |
| --- | --- |
| 启动 | `libIMDB.so` 的 ELF 地址 `0xD8B4…0xD8C4` 有连续五个重定位项，指向库名及 Init、Exit、Sus、Res 入口名。ScalarDaemon_Init（S `0x00139494`） 有条件地初始化单例、注册观察者。initialize（S `0x0013AAE6`） 注册模型参数并建立持久参数条目。启动表不能证明所有模式都启用该服务 |
| 客户端到相机 | SDComServer::initialize（S `0x001617FC`） 创建 SDComIPC 并等待连接。onCommandRequested（S `0x00161648`） 读取消息 ID 和来源，交给 `ScalarDaemon::dispatchCommand`。后者按状态转入任务管理器或拒绝命令。相机参数处理器同时构造同步和异步处理对象 |
| 相机到客户端 | O 的 `ScalarView::EventHandler` 在 `0x00137FFC` 调用 `ScalarDaemonIf::onSystemEventReceived`。S 的事件接收函数（S `0x0013ABE0`） 保存当前线程及 ViewBase，上交 EventDispatcher，返回时清除上下文。另有参数观察者和面向客户端的事件发送函数 |
| 命令响应与主动通知 | `SDComServer::sendResponse` 和 `sendEvent` 是不同函数，分别在 S `0x0016194E` 和 `0x00161A5E` 调用 `SDComIPC::send`。这两种客户端输出与向模型提交设置分开 |

**合理推测**　它适合作为客户端复用摄影能力的中间层。服务端与原厂宿主之间有双向回调。现有证据没有确定它属于独立进程，也不能据此认定任意应用都能访问。

## 2　setSteadyShotStill 是提交还是通知

**已验证　提交设置请求。** 依据来自调用者、参数方向和下游事件三个方面。

1. 异步处理器 execute（S `0x0016B034`） 在设置开始与结束之间调用 `setParameters`。后者在 S 0x0016A782…0x0016A7B0（S `0x00169B28`） 读取三个对象的值及各自的 `+4` 标志，至少一个标志非零才调用目标函数。第一项的 GOT 重定位指向 `CommandProcessorCameraSetParameters::s_steadyShotStill`。
2. 目标函数 S 0x0014B800 建立 SysParamList。若开关标志成立，用第一个整数构造 PrmNumber，加入键 `0x176`。另两项独立受标志控制。末尾将 `3`、`0x1C` 和参数列表放入参数寄存器，在 `0x0014B890` 尾跳至 `SystemEventIssuerCommon::issueEvent`。因此只改开关时，可以只提交开关键。
3. 模型号解析（S `0x0015304C`） 的 case 3 指向 `model/SCALAR_STILL_REC`。第一个 issueEvent 重载（S `0x0014E298`） 取得模型 ID 和全局事件号，分别放入键 7 与 8，以 `0x11004003` 和参数 2 调用第二个重载（S `0x0014D504`）。后者构造 Event 并附带参数列表，回调为空时销毁事件并返回失败，回调存在时在 `0x0014D54C` 调用它。提交成功只说明经过此路径，不能证明设置已生效。

**已验证　状态通知另有入口。** 设置表 `s_ADParamKeyConvTable` 的第 75 行（从零计，S `0x001FD824`）含客户端键 `0x14B`、字段 `0x1456`、转换号 `0x2E` 和指向开关对象的重定位。相反方向有以下独立证据。

- `g_sdComEventGroupList` 中的 `0x2025` 组指向 S `0x002175E4`。按创建循环（S `0x0013BAFC`）的 32 字节步长，第 22 项在 `0x002178A4`，名称为 `CAMERA_SETTING_STEADYSHOT_STILL`。同一记录重定位到参数列表及 `CameraEventSteadyShotStillParamCb`。
- 回调 S 0x001594C0 读取 ParameterEntry。对开关条目 `0x1457`，经 `convertDtoAValue(…,0x2E)` 转为客户端值，构造键 `0x14B` 的 SDComMsgIntParam 并加入输出列表。
- 组元素的 notify（S `0x0015F860`） 通过回调填表，成功后交给 `notifyUpdated`，再由事件组与 SDComServer::sendEvent（S `0x001619AC`） 负责向客户端发送。分组及订阅会影响发送时机。

两边使用同一客户端键，但数据方向相反。未仅凭 `0x1456` 与 `0x1457` 相邻就将它们解释成物理反馈，也未证明每次设置一定产生一次通知。

## 3　与原厂菜单共用到哪一层

**已验证**　以非视频、非全景的普通拍照分支为对照。

| 层次 | 原厂菜单 | Scalar 设置请求 |
| --- | --- | --- |
| 入口 | V 的开关处理类，经 `CmnViewModelIfWrapper` | S 的 `CommandProcessorCameraSetParameters`，经 `SystemEventIssuerCameraParameter` |
| 原始模型标识 | V 0x00393190 返回 `@M00F` | S 将枚举 3 转成 `model/SCALAR_STILL_REC` |
| 操作与参数 | V `0x003BD846 / 0x003BD856`，键 `0x176`、操作 `0x1C` | S `0x0014B836 / 0x0014B882`，相同键与操作。尚未证明两端所有输入枚举都等价 |
| 事件封装 | O `viewManagerIf::requestModelExecute` 进入 `createRequestModelExecuteEvent` | S 进入两个 `issueEvent` 重载 |
| 共用结构 | 两者都使用 `Event`、`ParamList`、`0x11004003`、键 7 与 8 | Scalar 另有 SysParamList 中间对象，最终交出内部 ParamList |
| 投递 | O `0x007C60D8` 尾跳到 `EventManager::push` | 宿主回调 O `0x001370DE` 尾跳到相同 PLT 项 `0x000FD79C`，两边第三参数都为 true |

### 证明共用的关键连接

**已验证**　ScalarView::Create（O `0x00137BF4`） 调用 O `0x00137914`。初始化代码（O `0x00137914`） 在 `0x00137ABA` 和 `0x00137AC2` 分别注册投递和事件号转换回调。还原两处 PC 相对取址得到 Thumb 指针 `0x001370C9` 与 `0x00137229`。

- 投递回调（O `0x001370C8`） 读取 `g_pEvtMgr` 并调用 `EventManager::push`。管理器初始化（O `0x007C2CFC`） 在 `0x007C2D7C` 和 `0x007C2D7E` 把同一个寄存器的值写入对象 `+0x10` 与该全局指针。菜单侧的投递函数（O `0x007C60CC`） 同样从传入对象的 `+0x10` 取管理器。运行时对象身份仍需核对。
- 事件号回调（O `0x00137228`） 直接尾跳 O `0x0014EA8C`，菜单包装函数也调用它。S 中两组 setter 与读取点分别使用相同的 `s_postEventFunc`、`s_getEventIdFunc` 重定位槽。注册有单例及对象存在性检查。

**已验证**　还存在共用摄影模型实现的证据。O `ModelStillRecToInstance` 调用构造函数 `0x0066A7CC`，主虚表地址点为 `0x00FCF088`，RTTI 为 `ModelStillRec`。

- 虚表 `+0x30` 指向 `0x00661AD0`，经 `0x006618F0` 调用 0x006603F8。该函数比较当前对象的模型 ID 与 `model/STILL_REC`、`model/SCALAR_STILL_REC` 等名称生成的 ID，并走不同分支。同一类能够区分不同模型上下文。
- 虚表 `+0x44` 指向 P1.1.a 已检查的 `0x00669E4C`。其分派汇编（O `0x00669E4C`）在 `0x00675922` 判断操作号 `0x1C`，于 `0x00675B1A` 调用 `0x006729EC` 读取开关键。从模型实现看，两入口与同一功能处理分支相容。

**合理推测**　两个入口复用静态拍摄模型服务，可能采用不同实例或不同模型树。O 的注册汇编（O `0x003C75A8`）在 `0x003C7738` 与 `0x003C93EC` 分别把 `@M00F`、`@M0EC` 关联到 `ModelStillRecToInstance`。但 IdGenerator::Get（O `0x0014E97C`） 对紧凑键和具名字符串使用不同路径，后者依赖 IdTable。未独立证明 `model/SCALAR_STILL_REC` 解析为 `@M0EC`，也未闭合两次请求从队列到接收实例的全部边。**可确认共用框架和模型实现，不能宣称实机上是同一实例或两次请求必经同一分支。**

## 4　界面与可复用服务如何划分

| 分工 | 模块或类 | 证据与复用范围 |
| --- | --- | --- |
| 原厂界面 | UXC、`CautionConfig.so`、`viewUnified4.so`、V 的菜单包装与处理类 | 关联文字、控件、选项、限制判断与模型请求。Scalar 设置函数本身没有经过这些菜单处理类 |
| 宿主衔接 | O 的 `ScalarView`、`viewManagerIf` 与 S 的 `ScalarDaemonIf` | 注册回调、提供 ViewBase、接收系统事件。复用时仍需宿主上下文 |
| 摄影模型 | O 的 `ModelStillRec` 与参数处理分支 | 接收操作号和参数列表，包含多个模型上下文。提供复用摄影逻辑的候选边界 |
| 客户端服务 | S 的 SDComServer、命令处理器、ParameterStorage、EventDispatcher | 命令、状态、订阅与响应均有独立实现。设置请求可以从菜单以外的入口表达 |
| 通用基础设施 | O 的 EventManager、IdGenerator、ParamList，`libsdcom.so` | 提供投递、名称解析、参数容器与通信。只有这些组件无法完成拍摄 |

这个划分按已观察的代码职责进行。同一个 `libObj.so` 同时容纳宿主界面和模型服务，不能按整个文件划分前后端。

## 5　独立开发原生摄影程序是否有依据

**合理推测**　有依据优先研究“自定义前端复用原厂摄影服务”。本例显示菜单以外的客户端可以用同一种模型请求结构表达设置。它支持前端与摄影逻辑可分离的架构设想。

**尚未验证**　现有证据不能证明第三方原生程序可以脱离原厂宿主独立启动、接管取景并完成拍摄。还需要以下条件。

1. **入口和生命周期。** 确认系统支持的程序加载方式、客户端身份、连接条件、前后台切换、资源仲裁、退出和原厂界面恢复。服务导出符号不能替代这些契约。
2. **服务接口。** 核实可用的客户端库、ABI、参数单位、枚举及所有权。还需查明模型名映射、命令完成与状态通知的对应、失败及取消语义。只找到设置函数不足以形成可调用的 SDK。
3. **最小拍摄流程。** 尚需分别验证取景画面获取与显示、输入事件、曝光与对焦、快门请求、成片写入与完成通知。一个开关样例无法证明这些能力均对同一客户端开放。
4. **实机证据。** 在可用且获授权的运行环境验证原厂菜单与合法客户端的状态一致性、实际模型实例、资源互斥与退出恢复。当前无实机观测。

**文献报告**　本次没有借用其他机型或外部项目结论。全程离线，只读使用原工程，S 单独临时导入后丢弃。未运行机内程序、连接设备或继续分析防抖执行器。本地复核了参数映射及 62 个调用点和尾跳。初步导出出现错误尾跳和空汇编，本文使用重新分析后的结果。O 的大型登记函数 `0x003C75A8` 未生成伪代码，该处以汇编、文字取址和 PLT 重定位核对。
