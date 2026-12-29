# A7R2-CFW

**Sony α7R II · ILCE-7RM2 · Firmware 4.01**

[简体中文](README.zh-CN.md) · [Methods](docs/METHODS.md) · [Data](data/README.md) · [Roadmap](ROADMAP.md)

What changes when you leave the stock shooting screen and open a camera app? This independent project traces that handoff from menu resources through Scalar requests to Sony's still photography models.

**Research snapshot v0.1.0** covers offline analysis through P1.2. There is no installable firmware in this repository. No camera connection is required.

## Try it without a camera

With Python 3.8+ and the standard library, run these commands from the repository root.

```sh
python -B tools/compare_paths.py
python -B -X utf8 -m unittest discover -v
```

The first command rebuilds three model paths and prints a directional request matrix. Find `DA_NEUTRAL` at position 38 on all three paths. Then compare row 2, column 3 with row 3, column 2. Only the first combination passes that particular check. The 11 public tests check data consistency, error handling and local label matching.

## Findings

| Question | Static evidence for this build | Still unknown |
| --- | --- | --- |
| Can we read the native menus? | 209 UXC files parsed, with 5,084 shared string IDs per language across 34 languages. | How the UI binds every string to a visible control. |
| What does a SteadyShot change do? | The stills setter submits a model request. A separate observer constructs a client notification. | When a physical change takes effect. |
| Do the stock and Scalar paths share camera code? | Two model IDs use one `ModelStillRecToInstance` factory. The view manager selects at most one tree controller. | Which instances survive an app switch and whether exposures can overlap. |

```mermaid
flowchart TD
    A["DA_NEUTRAL · T118"] --> B["Stock stills · T00F"]
    A --> C["Mixed stills · T0E3"]
    A --> D["Scalar stills · T117"]
    D --> E["Scalar stills patch · T133"]
    B --> F["STILL_REC · M00F"]
    C --> F
    D --> G["SCALAR_STILL_REC · M0EC"]
    F --> H["ModelStillRecToInstance"]
    G --> H
```

The diagram omits intermediate tree nodes. Its edges show registration relationships. They do not specify runtime order.

## Research notes

The detailed reports are in Chinese. The [English methods guide](docs/METHODS.md) explains the checks, address conventions and limits of the evidence.

| Stage | What to read |
| --- | --- |
| P0 | [Read-only installer inventory](p0.py) and [reference metadata](baseline.json) |
| P1.1 | [XDB and UXC layout](docs/P11_RESOURCES.md) and [resource parser](tools/p11_resources.py) |
| P1.1.a | [SteadyShot settings](docs/P11A_STEADYSHOT.md) and [architecture diagram](docs/P11A_STEADYSHOT.svg) |
| P1.1.b | [ScalarDaemon requests and notifications](docs/P11B_SCALAR.md) |
| P1.2 | [Camera lifecycle and resource ownership](docs/P12_LIFECYCLE.md) and [lifecycle diagram](docs/P12_LIFECYCLE.svg) |

The [optional checks](docs/METHODS.md) require separately obtained local inputs. Firmware, extracted assets, full string tables, Ghidra projects and disassembly are excluded. Please read the [contribution guide](CONTRIBUTING.md) before sharing a finding.

This project is independent of Sony. No redistribution license has been selected for this snapshot.
