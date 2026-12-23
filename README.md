# PCB Artboard · PCB 艺术板工坊

**一张图生成嘉立创 EDA 工程，再从 Gerber 核对哪些金色图案能露出来。**

参赛话题 `#嘉立创EDA AI生态热身赛` · 工具生态赛道 · v0.1.0 开发中 · MIT

[开发路线与验收指标](docs/roadmap.md) · [赛事主页](https://oshwhub.com/activities/ai-hardware-tool-ecosystem) · [许可](LICENSE)

## 为什么要检查导出的文件

画一张黑金纪念卡时，编辑器里能看到铜图案。如果阻焊层没有在相同位置开窗，黑油就会盖住图案。另一次彩印试验中，编辑器有图，导出的制造包却缺少彩印层。

PCB Artboard 面向制作纪念卡、徽章、产品标识的创客和硬件工程师。首版聚焦无电气功能的装饰板。CLI 可独立运行，后续通过 MCP 让 AI 助手调用同一套工具。

**当前可试用**　图片分层、尺寸规划、生成 EDA 脚本和 Gerber 基础筛查。两种工艺均已在嘉立创 EDA 专业版 4.1.105 建板、保存、截图和导出。

| 黑金分层 · 编辑器图层配色 | 白油彩印 · 编辑器图层配色 |
|---|---|
| ![黑金样卡](docs/gold-editor.png) | ![彩印样卡](docs/color-editor.png) |

两张图来自同一张程序生成的样卡。红色表示顶铜，黄色表示丝印。截图只展示编辑器状态，实物颜色待打样核对。

**参赛版目标**　把设计意图、可编辑工程和实际导出文件逐项对照。用户可以看到漏开的区域、确认修复方案，再用新导出的 Gerber 验证结果。最后用同版实物照片对照预览。

## 核心演示设计

将一张黑金卡的阻焊开窗整体平移，保持图元数不变。旧检查可能通过。参赛版要在叠图上标出被遮住的金色笔画，报告缺失面积和位置。用户确认后，在工程副本中重建开窗，重新导出并复验。原始文件保留，便于评委独立复查。

第二个案例使用白油彩印卡，分别检查彩印制造层和沉金边框。即使彩印存在，缺失的边框仍应单独报错。

## 快速复现

使用 Python 3.10 或更高版本。在项目根目录执行以下命令。前三个案例均可离线运行，无需大模型或 EDA 客户端。首次安装需取得 Pillow 和 NumPy 等依赖。

```powershell
python -m pip install -e .
pcb-art presets --json
python examples/make_samples.py
```

### C1 · 计算黑金卡尺寸

```powershell
pcb-art plan examples/samples/card_900x1800.png --preset gold
```

预期板框为 100 × 200 mm，图幅满版，输出顶铜、阻焊开窗、白丝印和板框，对应层号 1、5、3、11。

### C2 · 生成黑金分层素材

```powershell
pcb-art build examples/samples/card_900x1800.png --preset gold --out runs/gold --dry-run
```

预期生成 `runs/gold/assets/gold.png`、`assets/silk.png`、`build_plan.json` 和 `build.js`。计划中铜图案和开窗共用 gold 素材。可对照两张掩膜检查金色主体和白色高光。

### C3 · 切换白油彩印并观察分辨率告警

```powershell
pcb-art build examples/samples/card_900x1800.png --preset color --out runs/color --dry-run
```

预期生成 `runs/color/assets/art.png`、计划和脚本。96 mm 图宽加两侧各 2 mm 留白，板框为 100 × 196 mm，圆角 R3。沉金框内缩 1.2 mm，铜线宽 16 mil，开窗宽 20 mil。有效分辨率约 238 dpi，低于预设建议的 300 dpi，报告会提示细节风险。

### C4 · 真实 EDA 联调

需要安装带 `lceda-pro` CLI 的嘉立创 EDA 专业版。以下命令会启动 EDA 并创建工程。将输出与离线案例分开保存。

```powershell
pcb-art build examples/samples/card_900x1800.png --preset gold --out runs/eda-gold
pcb-art build examples/samples/card_900x1800.png --preset color --out runs/eda-color
pcb-art check runs/eda-color/artboard_gerber.zip --plan runs/eda-color/build_plan.json --json
```

产物包括 EDA 工程、编辑器截图、Gerber 压缩包及 `dfm_report.json`。单独执行 check 时建议传入对应计划，以便判断应有的图层和板框尺寸。退出码 0 表示当前检查未报失败，仍可能有警告。退出码 2 表示检查失败。

默认创建新工程。提供 `--project-uuid` 和 `--pcb-uuid` 会替换指定 PCB 的对象、图像和折线，仅用于专用艺术板副本。

### C5 · 关闭后重开验证

在同一台电脑上，把下面的目录换成 EDA 新工程的存放根目录。脚本按构建记录寻找 `工程名/工程名.eprj3`，为每个工程启动独立无头会话，检查 PCB 标识以及四个关键图元的 ID 和图层。结果写入各输出目录的 `reopen_result.json`。

```powershell
python examples/verify_reopen.py "D:/EDA/projects" runs/eda-gold runs/eda-color
```

样卡实测中，黑金顶铜和阻焊层各有 4656 条坐标记录，彩印 FCTS 为 346495 字节。不同客户端版本的序列化结果可能不同，不能把这些数值当作合格阈值。

## 如何解读当前检查结果

- 顶铜与阻焊检查使用层内容和坐标数量比，无法确认空间重叠。错位开窗可能漏报。
- 彩印检查依据 FCTS 文件是否存在及大小，尚不能确认印刷内容、位置或颜色。
- 板框检查在提供计划且能读取边界时比较外接尺寸。复杂轮廓仍需人工复核。
- 当前结果只适合初筛。投产前仍需核对工艺选项、板厂规则、EDA DRC 和制造预览。

## 目标验收表

| 编号 | 验收内容 | 当前证据与状态 |
|---|---|---|
| A1 | 双工艺计划与离线构建 | C1–C3 样图已在本地 CLI 入口复验 |
| A2 | 几何、图像、计划及预设测试 | 含 A3 及 CLI 共 33 项本地通过，见 [CI](https://github.com/shiro-yume-hoshi/pcb-artboard/actions/workflows/tests.yml) |
| A3 | EDA 脚本与基础检查回归 | 已加入 [代码生成测试](tests/test_codegen.py) 和 [合成 Gerber 测试](tests/test_dfm.py) |
| A4 | 两种工艺真实建板、重开、导出 | C4、C5 双工艺样卡通过，已核对层 5 图元和 FCTS 文件 |
| A5 | 错位检测、区域定位、覆盖率 | 计划中，见路线图 M2 |
| A6 | 修复、重新导出、独立复验 | 计划中，见 M3 |
| A7 | 制造预览、实物对照、MCP | 计划中，见 M4–M5 |
| A8 | 公开仓库、开发记录、演示与发布 | 仓库和 CI 已公开，演示视频与正式发布待完成 |

```powershell
python -m unittest discover -s tests -v
```

路径回归说明：EDA 4.1.105 的 createPolygon 可接受连续坐标和重复 L 两种表示。生成器使用一个 L 加后续坐标，三点路径共 7 项。板框与边框另行显式闭合。

## 代码入口

- [预设](src/pcb_artboard/presets.py)、[分层](src/pcb_artboard/imaging.py)、[几何](src/pcb_artboard/geometry.py) 与 [计划](src/pcb_artboard/planner.py) 决定设计意图。
- [脚本生成](src/pcb_artboard/codegen.py) 与 [EDA 适配](src/pcb_artboard/eda.py) 负责建板和导出。
- [制造文件检查](src/pcb_artboard/dfm.py) 与 [CLI](src/pcb_artboard/cli.py) 提供独立复查入口。
