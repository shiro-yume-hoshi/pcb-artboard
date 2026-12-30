# PCB Artboard · PCB 艺术板工坊

**一张图生成嘉立创 EDA 工程，再从 Gerber 核对哪些金色图案能露出来。**

参赛话题 `#嘉立创EDA AI生态热身赛` · 工具生态赛道 · v0.4.0 · MIT

[开发路线与验收指标](docs/roadmap.md) · [赛事主页](https://oshwhub.com/activities/ai-hardware-tool-ecosystem) · [许可](LICENSE)

## 桌面工作台

使用带 Tk 的 Python 3.10 或更高版本。在仓库根目录执行 `python -m pip install .` 后运行 `pcb-art-studio`。Windows 也可在安装依赖后双击 `Artboard.cmd` 直接运行源码。

1. 选择 PNG 或 JPEG，切换黑金版画或彩色丝印。切换工艺会恢复该工艺的默认尺寸。缩略图仅示意分色、金框与留边，未模拟制造偏差。为控制内存占用，工作台限制彩印输出为 5000 万像素以内。
2. 调整图案宽度、留边和圆角。选择「离线生成方案」保存分层素材、方案和脚本，无需启动 EDA。
3. 选择「在 EDA 新建工程」并确认，调用本机嘉立创 EDA 专业版 CLI。每次输出写入工作目录下独立的 `artboard-runs/studio-*` 文件夹。
4. 「复验已有输出目录」选择包含 `build_plan.json`、`assets/` 和 `artboard_gerber.zip` 的原始建板目录。彩印另选对应的已保存工程文件。复验会打开交互预览，点击「打开本次输出」查看检查记录和诊断日志。离线方案尚无制造包，不能直接复验。

### 分层检查与修复对比

工作台上方的开关可单独预览沉金与丝印。复验后会在浏览器打开离线检测报告，支持叠加顶铜、阻焊开窗、实际露铜和丝印。选择「制造差异」会隐藏丝印，红色表示遮挡、蓝色表示缺铜、紫色表示额外露铜。覆盖率高仍可能存在局部遮挡，请同时检查面积和检测明细。

选择「修复前后对比」，先选原始黑金建板目录，再选含 `repair.json`、`before/` 和 `after/` 的已验证修复目录。移动下方滑块，左侧显示修复前，右侧显示修复后。两侧共用缩放比例和图层开关。也可以通过命令行生成同一份报告：

```sh
pcb-art preview RESULT/after/artboard_gerber.zip --plan BUILD/build_plan.json --repair-dir RESULT --out runs/comparison
```

将 BUILD 和 RESULT 替换为实际路径。工具从两个制造包重新计算面积，若与修复记录不一致则停止。生成的 `review.html` 内嵌全部图层，分享前请确认素材授权。

### 黑金局部分色

命令行构建可选用 `--detail-box 左 上 右 下`。坐标以原图左上角为原点，单位为像素。框内按椭圆范围提高局部对比，亮部转白丝印，中间调保留沉金，暗部留黑油。全图重新采样到约 0.16 mm 或更粗的网格，细小文字和纹理可能损失。网格间距不保证成品最小线宽或套印精度。请对比实际制造包并确认生产稿。

```sh
pcb-art build portrait.png --preset gold --art-width-mm 50 --margin-mm 2.1 --corner-radius-mm 3 --detail-box 218 857 399 1022 --dry-run --out runs/portrait
```

示例框来自 620 × 1186 px 竖图，其他图片需按主体位置调整。省略此选项沿用默认分色。

## 为什么要检查导出的文件

画一张黑金纪念卡时，编辑器里能看到铜图案。如果阻焊层没有在相同位置开窗，黑油就会盖住图案。另一次彩印试验中，编辑器有图，导出的制造包却缺少彩印层。

PCB Artboard 面向制作纪念卡、徽章、产品标识的创客和硬件工程师。首版聚焦无电气功能的装饰板。CLI 可独立运行，AI 助手可通过本地 MCP 服务调用同一套工具。

**当前可试用**　图片分层、尺寸规划、生成 EDA 脚本和 Gerber 露铜几何核对。两种工艺均已在嘉立创 EDA 专业版 4.1.105 建板、保存、截图和导出。

| 黑金分层 · 编辑器图层配色 | 白油彩印 · 编辑器图层配色 |
|---|---|
| ![黑金样卡](docs/gold-editor.png) | ![彩印样卡](docs/color-editor.png) |

两张图来自同一张程序生成的样卡。红色表示顶铜，黄色表示丝印。截图只展示编辑器状态，实物颜色待打样核对。

### 实测发现：铜和开窗一起放大

原始金框距板边 2 mm，旧版却把有效前景拉伸到了整板。即便顶铜和开窗完全重合，原图目标仍有近五分之一没被覆盖。新版按各层前景在原图中的位置与尺寸放置。下图来自两次真实 Gerber 导出与同一份目标掩膜的对照。

| 整板放置 · 覆盖 80.65% | 按前景边界放置 · 覆盖 98.37% |
|---|---|
| ![旧版金框偏离目标](docs/exposure-before.png) | ![新版金框回到目标位置](docs/exposure-after.png) |

金色为正确露铜，蓝色为缺铜，紫色为额外露铜。两版均无阻焊遮挡，仍存在自动描边偏差。

**当前实现** 将金色掩膜的前景像素合并为带孔多边形，保存为 `assets/gold_paths.json`，铜和开窗共用相同边界。白丝印继续使用 EDA 自动描边。真实新工程导出后，程序样卡覆盖率为 99.999897%，本地插画为 99.999797%。参考目标是分层后的掩膜，数值不代表实物精度。细节较密的图片可能产生大量折线，投产前仍需检查最小加工尺寸。

默认新建使用独立无头会话和唯一工程名。冷启动预留 22 秒，随后检查工程服务，限时执行一次新建，按工程标识轮询 PCB。显式设置工程名时请使用未占用的名称。若返回超时，先查看 `build_result.json` 和工程目录，确认是否已落盘，避免重复创建。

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

### C6 · 离线复现等坐标数错位

安装新版依赖 Shapely 后，执行以下命令。

```powershell
python examples/exposure_demo.py
```

脚本在 `runs/exposure-demo` 生成两份合成包。10 × 10 mm 方形开窗右移 2 mm，坐标数保持不变。对齐组覆盖率应为 100%，错位组应为 80%，遮挡 20 mm²。脚本验证两组结果，预期中的失败被正确拦截时脚本退出码为 0。合成包仅供测试。

对真实导出使用匹配的计划，保留计划旁的 `assets/gold.png`。彩印使用计划中的沉金框中心线和铜线宽作为目标。

```powershell
pcb-art check runs/eda-gold/artboard_gerber.zip --plan runs/eda-gold/build_plan.json --geometry-out runs/eda-gold/review
```

打开输出目录中的 `geometry_report.json` 查看面积和毫米坐标范围。仅当本次报告给出 overlay 字段时读取 `exposure.png`。金色为正确露铜，蓝色为缺铜，红色为阻焊遮挡，紫色为额外露铜。极细差异以面积数据为准。

几何检查只支持嘉立创毫米绝对坐标、直线单轮廓填充和圆形光圈直线。反极性、圆弧、未知指令或缺失目标返回 unknown，退出码 2。内部筛查阈值为目标覆盖率至少 99%、额外露铜面积至多占目标的 1%，且没有可测的阻焊遮挡和计划板框外铜。阈值用于项目回归，不能代替板厂工艺要求。彩印的几何结论仅适用于沉金框。

### C7 · 在工程副本中自动修复开窗

只支持本工具生成的独立黑金板，要求保留原始构建目录及其 Gerber，且 PCB1 仅有登记的装饰图元。请关闭工程。以下 PowerShell 示例接续 C4，将第一行替换为本机新工程的实际文件路径。

```powershell
$file = "D:/EDA/projects/ArtExample/ArtExample.eprj3"
python examples/opening_defect.py $file runs/fault shift
$fault = (Get-ChildItem runs/fault -Recurse -Filter *.eprj3 -File).FullName
pcb-art repair --run runs/eda-gold --project $fault --out runs/preview
pcb-art repair --run runs/eda-gold --project $fault --out runs/repaired --apply
```

第一条 Python 命令只用于制造测试故障，在独立副本中将开窗向右移 1 mm。也可以用 missing 模拟开窗丢失，使用新的输出目录。真实故障直接将工程路径传给 repair。默认只生成估算的 preview.png 和 repair.json。复核后加 --apply，程序会创建 before 和 after 两个副本，分别在 EDA 中重开、导出并独立检查。源工程不写入。仅在 repair.json 的 verified 为 true 时使用 after 的结果。

| 右移 1 mm · 红色为遮挡 | 复位后 · 遮挡为零 |
|---|---|
| ![错位](docs/repair-before.png) | ![修复](docs/repair-after.png) |

首次从磁盘重开与原始导出相比允许 4.5 毫米格式的坐标末位相差 1（0.00001 mm）。修复前后严格比较 GTL、GBL、GKO、GTO、GBO、GBS 的绘制指令及所用光圈，忽略注释与未使用的光圈。验证范围不包括彩印内容或电气功能。工具拒绝未知电气图元、锁定对象、形状不同的开窗以及没有故障的板。

### C8 · 核对彩印工程

使用同一次构建的工程、计划和输出包。以下示例的工程名需要换成 C4 的彩印工程名。

```powershell
$color = "D:/EDA/projects/ArtColor/ArtColor.eprj3"
pcb-art check runs/eda-color/artboard_gerber.zip --plan runs/eda-color/build_plan.json --color-project $color --geometry-out runs/color-review
```

检查程序按构建记录查找 PCB1 的顶层图像，解析对象引用的 PNG，与构建目录中的 `assets/art.png` 逐像素比较，核对位置、尺寸、旋转、镜像、底色和默认色。需要保留 `build_result.json`。报告以 `color_project` 表示工程检查，`color_print_layer` 仅表示制造文件存在及大小检查。原图缩放为打印素材时造成的细节损失不在比对范围内。

### C9 · 离线交互预览

```powershell
pcb-art preview runs/eda-gold/artboard_gerber.zip --plan runs/eda-gold/build_plan.json --out runs/proof-gold
pcb-art preview runs/eda-color/artboard_gerber.zip --plan runs/eda-color/build_plan.json --color-project $color --out runs/proof-color
```

用浏览器打开输出目录中的 **review.html**。点击“制造差异”查看遮挡、缺铜和额外露铜，拖动缩放条检查局部。页面内嵌图像，能离线使用。另有 `preview.png` 和 `preview.json`。公开分享前先确认素材授权。

沉金显示 GTL 与 GTS 的实际交集，普通丝印使用 GTO。板框轮廓取自构建计划，彩印使用通过 C8 比对的图片。页面仅模拟平面外观，不能判断 FCTS 的最终印刷内容。生成预览成功不等于制造检查通过。

### C10 · 批量复验修复效果

准备关闭的 C4 黑金工程及原始构建目录，使用新的输出目录。

```powershell
python examples/repair_batch.py --source $file runs/eda-gold --out runs/repair-batch
```

脚本按顺序生成 1 个开窗缺失和 9 个偏移副本。每组都重新导出修复前后的 Gerber 并记录覆盖率、遮挡面积和六个非目标层的对照结果。连续两次失败会提前停止。可用 `--cases 7` 和新的输出目录单独重试。原批次结果不覆盖。多组偏移用于验证算法，不能替代不同图案的泛化测试。

### C11 · MCP 客户端端到端验证

在项目根目录执行下列命令，安装可选的 Python MCP SDK 并启动一次独立客户端测试。无需模型密钥或 EDA。首次安装需下载依赖。

```powershell
python -m pip install -e ".[mcp]"
python examples/make_samples.py
python examples/exposure_demo.py
python examples/mcp_smoke.py
```

预期输出 100 × 200 mm 样卡计划、离线构建目录和故意错位样本的检查结果（`ok=false`，覆盖率 80%），最后给出可离线打开的 review.html。需要在真实 EDA 新建一份黑金样卡并验证时，使用 `python examples/mcp_smoke.py --build-eda`。

接入支持 stdio 的客户端时，按自己的安装路径填写配置。建议把 root 指向专用工作目录，其中放置可信的图片、计划、工程和 Gerber 包。

```json
{
  "mcpServers": {
    "pcb-artboard": {
      "command": "D:/artboard/.venv/Scripts/python.exe",
      "args": ["-m", "pcb_artboard.mcp_server", "--root", "D:/artboard/work"]
    }
  }
}
```

| 工具 | 输入与结果 |
|---|---|
| artboard_presets | 无参数，返回工艺及真实建板是否启用 |
| artboard_plan | image、preset，可选 art_width_mm、margin_mm、corner_radius_mm |
| artboard_build | 同上，默认 dry_run=true，返回计划和脚本路径 |
| artboard_check | gerber、plan，可选 color_project，返回基础与几何检查及输出目录 |
| artboard_preview | 同上，彩印必须提供 color_project，返回页面、PNG 和面积数据 |

输入路径可相对 root，或使用其内的绝对路径。每次写入均新建 `artboard-runs` 子目录。真实建板需要同时给服务启动参数追加 `--enable-eda` 并在调用时明确设置 `dry_run=false`。服务不开放覆盖已有工程、指定可执行文件或自动修复的参数。真实建板返回的 initial_checks 是初筛，需把返回的 gerber 与 plan 传给 artboard_check 做几何复核。工具成功执行也可能返回 `ok=false`，请查看 checks。

修复复验每次先独立探测工程，核对唯一的 PCB 标识。只有加载超时且确认已关闭会话才重开一次，诊断保存在各副本目录的 probe-1.json 和可选 probe-2.json。标识不符或关闭失败时停止，导出阶段不重试。

## 如何解读当前检查结果

- 默认 build 和 check 仍使用层内容和坐标数量比做初筛。需显式指定 `--geometry-out` 才能验证空间重叠。
- 彩印检查依据 FCTS 文件是否存在及大小，尚不能确认印刷内容、位置或颜色。
- 板框检查在提供计划且能读取边界时比较外接尺寸。复杂轮廓仍需人工复核。
- 当前结果只适合初筛。投产前仍需核对工艺选项、板厂规则、EDA DRC 和制造预览。

## 目标验收表

| 编号 | 验收内容 | 当前证据与状态 |
|---|---|---|
| A1 | 双工艺计划与离线构建 | C1–C3 样图已在本地 CLI 入口复验 |
| A2 | 几何、图像、计划及预设测试 | 含 A3 及 CLI 和露铜验证，见 [CI](https://github.com/shiro-yume-hoshi/pcb-artboard/actions/workflows/tests.yml) |
| A3 | EDA 脚本与基础检查回归 | 已加入 [代码生成测试](tests/test_codegen.py) 和 [合成 Gerber 测试](tests/test_dfm.py) |
| A4 | 两种工艺真实建板、重开、导出 | C4、C5 双工艺样卡通过，已核对层 5 图元和 FCTS 文件 |
| A5 | 错位检测、区域定位、覆盖率 | C6 及真实包已验证，解析范围和局限见上文 |
| A6 | 修复、重新导出、独立复验 | C10 单图案串行首轮 9/10，超时项重试通过，见[实测记录](docs/repair-benchmark.json) |
| A7 | 制造预览、实物对照、MCP | C8 工程核验、C9 离线预览及 C11 MCP 已实现，实物对照待完成 |
| A8 | 公开仓库、开发记录、演示与发布 | 仓库和 CI 已公开，演示视频与正式发布待完成 |

```powershell
python -m unittest discover -s tests -v
```

路径回归说明：EDA 4.1.105 的 createPolygon 可接受连续坐标和重复 L 两种表示。生成器使用一个 L 加后续坐标，三点路径共 7 项。板框与边框另行显式闭合。

## 代码入口

- [预设](src/pcb_artboard/presets.py)、[分层](src/pcb_artboard/imaging.py)、[几何](src/pcb_artboard/geometry.py) 与 [计划](src/pcb_artboard/planner.py) 决定设计意图。
- [脚本生成](src/pcb_artboard/codegen.py) 与 [EDA 适配](src/pcb_artboard/eda.py) 负责建板和导出。
- [制造文件检查](src/pcb_artboard/dfm.py) 与 [CLI](src/pcb_artboard/cli.py) 提供独立复查入口。
