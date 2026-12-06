# Cartridge Fieldpack · 教材选课打包台

[English](README.md) · [打开可操作示例](https://master-626.github.io/cartridge-fieldpack/demo.html) · [下载离线版](https://github.com/Master-626/cartridge-fieldpack/releases/tag/v1.0.0) · [看实际操作](https://master-626.github.io/cartridge-fieldpack/#watch)

![原创实操界面与课程资源清单](docs/media/cover.png)

想把两节野外课交给同事，却不想把整本教师用书也送过去？用 Fieldpack 在静态 Common Cartridge 1.1 的课程树里选课，先看哪些文件必须同行，再导出新的课程包和独立回执。不登录 LMS，不执行教材代码，不改原书。命令行工具仅使用 Python 标准库，支持 **Python 3.10+**。

实拍对照：[完整三课的源端选课台](docs/media/source-selection.png) → [实际两课交付件](docs/media/sealed-pack.png)。另有[操作录像文字版](docs/media/README.md)。

| 教师侧原课程 | 交付后的选编课 |
| --- | --- |
| ![源课程中可见三节课](docs/media/source-selection.png) | ![交付课程仅保留两节课](docs/media/sealed-pack.png) |

## 从选课到交接

**源码版：** 在仓库根目录直接执行，无需安装运行时依赖：

```sh
python -m fieldpack review examples/course.imscc --out field-desk
python -m fieldpack pack examples/course.imscc examples/selection.json --out class-set
python -m fieldpack verify examples/course.imscc class-set
```

**离线发行版：** 下载并解压 **offline.zip**，双击 `docs/demo.html` 即可试用；也可用压缩包附带的 `.pyz` 执行相同命令：

```sh
python cartridge-fieldpack.pyz review examples/course.imscc --out field-desk
python cartridge-fieldpack.pyz pack examples/course.imscc examples/selection.json --out class-set
python cartridge-fieldpack.pyz verify examples/course.imscc class-set
```

第一步生成 `field-desk/index.html`。用浏览器打开，勾选课程树中的具体课时，检查共享资源及关联路径，导出自己的选择单。第二步先用示例选择单跑通；使用自己的选择时，把第二个输入换成导出的 JSON，输出到**新目录**。第三步用原包核验。输出目录的父目录必须已存在。`.pyz` 随离线发行版提供，源码仓库使用 `python -m fieldpack`。

恢复已保存的选择可用 `python -m fieldpack review SOURCE --selection SELECTION.json --out NEWDIR`。在命令后加 `--help` 查看参数。

打包前可先预检，不创建任何文件或目录：

```sh
python -m fieldpack pack examples/course.imscc examples/selection.json --dry-run
```

`--dry-run` 在内存中执行同样的校验与打包，报告课时数、资源数、去重后的内容文件数与字节数，以及新课程包的大小和 SHA-256。此时可省略 `--out`；即使提供该参数，也不会检查或使用输出路径。

打包目录含四个文件：`subset.imscc`（新课程包）、`selection.json`（绑定原包的选择单）、`receipt.json`（文件摘要与依赖证据）、`index.html`（仅展示所保留课时的交付台）。`verify` 重建并逐字节比对四件文件；缺失、多出或改动文件都会失败。请保留原包，并用相同版本的 Fieldpack 重放。

**给学生或同事的是 `class-set/subset.imscc`**。源码、完整选课台和回执不必随包发送；完整选课台可能透露未选材料的名称。选课关联不是隐私判定：若课文真的链接了答案、或同一资源声明携带答案，先在原包的副本里修正，再重新选课。

## 看得见的结果

原创《Pocket Transects》野外笔记有三节课。示例选前两节，两课共用的样式和剖线示意图仍可随包交接；第三课和单独保存的合成答案不应出现。直接检查[新课程包](docs/field-kit/subset.imscc)、[选择单](docs/field-kit/selection.json)和[交付回执](docs/field-kit/receipt.json)。[样例说明](docs/example.md)给出了独立检验方法。

- **源版本变了：** 选择单绑定原 ZIP 的 SHA-256。重新打开对应原包选课，不要手改摘要冒充复核。
- **引用不闭合或内容不支持：** 查看阻断位置，对照[支持范围](docs/format.md)在课程副本中修复，重新导出、选择和验证。
- **目标目录已存在：** 保留旧件，指定新目录；不用覆盖来恢复。
- **交付件经手后校验失败：** 隔离该副本，从原包重放或重新传输，然后再核验。

## 范围、验证及许可

支持单一课程树下的静态 CC 1.1 `webcontent` 资源、受支持的本地 HTML/CSS 引用、UTF-8 文本及 PNG/GIF/JPEG 图片。不支持脚本、远程资源、测验/LTI、PDF 或任意 HTML/CSS。选中资源声明的文件与必要依赖会一并带走；不会自动判断哪些文件属于答案或隐私。成功退出码为 **0**，拒绝输入、参数错误及 I/O 错误为 **2**。

[Canvas 文档](https://community.instructure.com/en/instructure/kb/articles/660735-how-do-i-select-specific-content-as-part-of-a-course-import)说明按项导入与关联文件的限制。Canvas 已有[平台侧导出 API](https://github.com/instructure/canvas-lms/blob/master/app/controllers/content_exports_api_controller.rb)；Fieldpack 处理的是**拿到离线包之后**的选课、依赖说明与二次分发。参考 [1EdTech 1.1 实施规范](https://www.imsglobal.org/cc/ccv1p1/imscc_profilev1p1-Implementation.html)。不替代 LMS、隐私审计或可访问性认证，不声称可处理全部测验、远程工具或任意 HTML/CSS。

运行程序、标准库 unittest 测试及离线发行版检查均无需第三方工具：

```sh
python -m unittest discover -s tests -v
python tools/build_demo.py --check
python tools/replay_release.py
```

Ruff 和 pytest 是可选的开发工具，安装开发依赖后可运行：

```sh
python -m pip install -e ".[dev]"
python -m ruff check .
python -m pytest
```

本地缺少 Playwright 或可用 Chromium 时，浏览器测试会跳过；但若 `ATLAS_REQUIRE_BROWSER=1` 或 `LANE_REQUIRE_BROWSER=1` 任一条件成立，缺少依赖或浏览器启动失败都会使测试失败。CI 浏览器任务同时设置这两个变量，必须使用真实浏览器；Playwright 或 Chromium 安装失败也会阻断该任务。

CI 在 Python 3.10、3.12 上运行 Ruff 和 pytest，并保留仅用标准库的离线发行版检查、必需的浏览器测试及独立课程包检查。

另见[架构](docs/architecture.md)、[媒体录制说明](docs/media/README.md)、[远端 CI](https://github.com/Master-626/cartridge-fieldpack/actions)。源码、原创教材和演示素材使用 [MIT 许可](LICENSE)。软件和示例写作有 AI 辅助；图和视频来自真实运行，不是界面效果图。
