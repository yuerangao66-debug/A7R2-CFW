# Methods and evidence · 复核方法与证据等级

[English overview](../README.md) · [中文主页](../README.zh-CN.md)

## What each test establishes

All commands run from the repository root. The reference run used CPython 3.12.7 on Windows. The tools require only the standard library. No tool starts the installer or communicates with a camera.

| Test suite | Input | Reference result | Scope |
| --- | --- | --- | --- |
| `python -B -X utf8 -m unittest discover -v` | Published data and small test strings | 11 passed | Tree ancestry, malformed links, pair ordering and negative controls |
| `python -B -X utf8 -m unittest -v tests.local_installer` | Separate Windows installer | 1 passed | Inventory and all 14 updater XML controls |
| `python -B -X utf8 -m unittest -v tests.local_resources` | Existing 4.01 UI resource directory | 14 passed | XDB names, UXC boundaries, ID sets, UTF-8, output round trips and invalid records |

All three suites ran with zero skips in the reference check. The two local suites fail if explicitly selected without the required input. Public tests check the published subset for consistency. They cannot independently verify the original binaries.

## Optional inputs

These PowerShell examples use paths relative to this repository. Substitute your own existing files. Never place samples in a commit or issue.

```powershell
$env:A7R2_SAMPLE = "./samples/Update_ILCE7RM2V401.exe"
python -B p0.py $env:A7R2_SAMPLE
python -B -X utf8 -m unittest -v tests.local_installer
```

The [baseline](../baseline.json) records a locally measured fingerprint for one 274,158,784-byte Windows package. A mismatch stops catalog processing. These metadata identify a sample. They do not establish authenticity.

```powershell
$env:A7R2_APP = "./samples/share/app"
python -B -X utf8 tools/p11_resources.py --app $env:A7R2_APP --out ./reports/p11
python -B -X utf8 -m unittest -v tests.local_resources
```

Use a separate output directory. The parser needs the resource directory including `global.xdb`, the UXC files and the related metadata. The reference run parsed 184,428 records from 209 UXC files. English and Simplified Chinese share 5,084 IDs, including 5 records with empty text on both sides. Empty slots and empty strings are counted separately. Reports contain original text and should remain local.

## Following the static evidence

The analysis used Ghidra 12.2 and a 32-bit little-endian ARM target. The reports specify address conventions per module. For the P1.2 shared libraries, the Ghidra image base adds `0x10000` to the ELF virtual address. The module table in `libIMDB.so` uses ELF addresses and `im.elf` uses program addresses. Map virtual addresses through the relevant load segment before reading file offsets. Thumb entry pointers carry a state bit.

Three observations illustrate the method.

1. Compare how the stills setter constructs a parameter list with how the observer reads one. The repeated key links the two representations. The direction of data flow distinguishes a request from a notification.
2. Check the two model IDs against the factory registrations, then inspect the allocation path. Common factory code alone cannot identify a live object.
3. Compare the Scalar request table to the view manager's tree control check. The two checks operate on different state. A stock view request has not been shown to increment Scalar's counter. See the [selected rows](../data/README.md).

## Evidence labels

| Label | What it means | 证据范围 |
| --- | --- | --- |
| Verified · 已验证 | Reproducible observation for the specified sample | 本版主要是静态证据，实机观察须单独标明 |
| Reported · 文献报告 | Attributed external report | 标明来源、版本及未复现部分 |
| Hypothesis · 合理推测 | Interpretation with an explicit test | 说明推理依据和可区分的其他解释 |
| Open · 尚未验证 | Evidence is missing | 未命中或跳过不能证明功能不存在 |

The published sample is limited to ILCE-7RM2 4.01. No runtime field trace is included. Ghidra exports, platform libraries, menu dumps and firmware are excluded.
