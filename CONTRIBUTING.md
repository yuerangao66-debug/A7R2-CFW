# Contributing · 参与研究

[English](README.md) · [中文](README.zh-CN.md)

The most useful first contribution is a reproducible observation. Reports from other cameras are welcome when labeled with their exact model and firmware version.

1. Give the camera model, firmware version, mode and relevant lens information. Omit serial numbers.
2. Label the evidence using the [four categories](docs/METHODS.md). Separate static observations from device observations.
3. Describe the starting state, ordinary user actions, expected result and observed result. Include failures and how often you repeated the check.
4. For static claims, include the module, address convention and the specific relationship you verified. For data changes, run `python -B -X utf8 -m unittest discover -v` and name any additional checks you ran.

Please keep firmware, executable samples, disassembly, complete resource dumps, credentials, device identifiers and personal metadata out of issues and pull requests. Do not interrupt a write or modify a camera to collect a report.

欢迎用中文提交观察。优先记录从原厂拍照进入应用列表、打开摄影应用、正常返回时的取景与按键变化。请区分屏幕现象和内部对象状态，图片恢复本身无法证明原实例仍然存在。只分享必要的文字、数据和自行绘制的示意图。
