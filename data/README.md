# Comparing model paths · 数据复核

[Overview](../README.md) · [P1.2 报告](../docs/P12_LIFECYCLE.md)

Run `python -B tools/compare_paths.py` from the repository root. This command reads only the two tables here.

## Registration paths

[trees.tsv](trees.tsv) contains 62 distinct registrations on three selected paths. The paths contain 138 nodes when their shared ancestors are counted separately. A blank parent marks the root. Compact IDs omit the leading `@`. The registration address is in `libObj.so`.

| Target | Depth including root | Model at target |
| --- | ---: | --- |
| `T00F` | 44 | `M00F` · stock stills |
| `T0E3` | 47 | `M00F` · mixed stills |
| `T133` | 47 | `M0F0` · patch, with parent `T117` using `M0EC` |

这三条配置路径共享从 `T001` 至 `T118` 的 38 个节点。它们反映模型树登记关系，不能据此判定启动顺序或当前存活的实例。`T0DC` 是混合拍摄路径的上级节点，申请它并不能证明 `T0E3` 已经激活。

## Directional request checks

[requests.tsv](requests.tsv) is a selection of 36 ordered pairs from the 256-entry Scalar table. The row address is in `libScalarDaemon.so`. The numbers 0, 2, 3, 5, 9 and 11 are decimal Scalar tree enumerations. They belong to a separate numbering system from the compact tree and model IDs.

`held` denotes a tree with a nonzero request count. `requested` is the incoming tree. A flag of 1 passes this particular pair check. Other checks can still reject the request. The full table contains 59 ones and 197 zeros. This subset cannot reproduce those totals.

按行读已有请求、按列读新申请。`2 → 3` 通过，`3 → 2` 受限。`5` 和 `2、3` 的四个跨树组合都受限。普通原厂树 `T00F` 没有对应的独立行。表内限制不能证明两种摄影环境在物理层面绝对互斥。
