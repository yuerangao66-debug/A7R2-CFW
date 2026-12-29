# A7R2-CFW

**Sony α7R II · ILCE-7RM2 · 固件 4.01**

[English](README.md) · [复核方法](docs/METHODS.md) · [数据说明](data/README.md) · [研究路线](ROADMAP.md)

从原厂取景界面进入摄影应用，相机会保留哪些服务，谁能申请拍摄资源？我们从菜单文字、设置请求和模型树入手，追踪两个摄影环境之间的关系。

**v0.1.0 是截至 P1.2 的离线研究记录。** 仓库内没有可刷写固件，也不需要连接相机。

## 不用固件即可复核

在仓库根目录运行以下命令。只需 Python 3.8 或更高版本，所有工具均使用标准库。

```sh
python -B tools/compare_paths.py
python -B -X utf8 -m unittest discover -v
```

三条模型路径的第 38 个共同节点是 `DA_NEUTRAL`。在请求矩阵中，找到行标为 2、列标为 3 的单元格，再把两个编号对调。前一个组合通过该项检查，反向组合受限。公开的 11 项测试覆盖路径、请求方向、异常输入和标签检索。实样复核另需自备安装包和已解出的资源目录。

## 阅读路线

| 阶段 | 主要发现 | 复核材料 |
| --- | --- | --- |
| P0 | 安装包目录含 28 项，14 份升级器 XML 不能当作机内菜单 | [清单工具](p0.py) · [基线元数据](baseline.json) |
| P1.1 | 解析 209 个 UXC，34 种语言各有 5,084 个对应 ID | [格式说明](docs/P11_RESOURCES.md) · [解析器](tools/p11_resources.py) |
| P1.1.a | 防抖开关、调整方式和焦距通过不同参数表达 | [静态分析](docs/P11A_STEADYSHOT.md) · [架构图](docs/P11A_STEADYSHOT.svg) |
| P1.1.b | 设置提交与状态通知由两条路径处理 | [Scalar 与原厂程序对照](docs/P11B_SCALAR.md) |
| P1.2 | 两个拍照模型使用相同的实例工厂，同一视图管理器最多选出一个模型树控制者 | [生命周期与资源所有权](docs/P12_LIFECYCLE.md) · [精选数据](data/README.md) |

![系统模块调度、应用切换与静态拍摄模型树](docs/P12_LIFECYCLE.svg)

进入应用列表、打开相机和拍照模型准备完成分别有自己的条件。当前材料仍无法确认两种模型是否同时驻留、能否并行曝光，以及谁最终持有图像缓冲区。

## 使用自己的 4.01 样本

下例使用 PowerShell。将 `A7R2_APP` 指向已有的 `share/app` 资源目录。仅复核界面资源时无需安装包。

```powershell
$env:A7R2_APP = "./samples/share/app"
python -B -X utf8 tools/p11_resources.py
python -B -X utf8 -m unittest -v tests.local_resources
```

成功后可在本地打开 `reports/p11/menu.html` 检索中英文菜单。完整导出只保存在本机。[复核方法](docs/METHODS.md)另列安装包清单检查、测试范围与证据分级。

本项目独立于 Sony。仓库不附带固件、原厂素材、完整菜单文本、Ghidra 工程或反编译输出。当前版本尚未选定再发布许可。欢迎按[参与说明](CONTRIBUTING.md)提交可复核的观察。
