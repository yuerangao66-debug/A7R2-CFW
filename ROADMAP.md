# Research roadmap · 研究路线

[English](README.md) · [中文](README.zh-CN.md)

| Stage | Scope | Evidence needed next |
| --- | --- | --- |
| P0 | Package inventory · 安装包清单 | Complete for the reference sample. Treat other builds separately. |
| P1.1 | Native UI · 界面资源 | Connect menu IDs to visible controls and compare observed labels. |
| P1.1.a–b | Settings and events · 设置与通知 | Identify the receiving instance and distinguish submission from completion. |
| P1.2 | Lifecycle · 生命周期 | Compare entering the app list, opening a camera app and returning to stock live view. |
| P2 | Device observations · 实机观测 | Record normal behavior on unmodified cameras, including negative results. |

## Open research questions

- **P3–P4**　Can a custom startup experience and shooting interface preserve the stock control model? Which operations require the original host?
- **P5–P6**　How do color profiles, RAW output, burst capture and video encoding interact with current processing limits?
- **P7–P8**　Which motion prediction, denoising, HDR and multi-frame techniques can be evaluated offline on independently supplied images?
- **P9**　What evidence would be needed to distinguish existing stabilization behavior from controllable sensor displacement?

上述方向均为研究问题。现阶段优先复核取景切换、操作响应、设置继承和保存完成时序。没有承诺可安装固件、硬件性能提升或新增相机功能。
