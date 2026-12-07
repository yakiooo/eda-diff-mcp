# EDA 工程变更审查 MCP（eda-diff-mcp）

> 给 `.eprj3` 工程做 git diff：输入两个版本，输出结构化 ECO 报告 + 高风险变更告警。

## 一句话定位

AI 辅助改版之后，工程师最怕的是"它到底动了哪里"。本项目直接解析嘉立创EDA专业版的 `.eprj3` 文件夹工程，对两个版本做**器件级、网络级、叠层级**的结构化 diff，把无声的工程改动变成可审阅的变更清单，并自动标记高风险操作（电源网络断裂、去耦电容被删、关键约束丢失等）。

## 为什么需要它

- AI 生成/改版工程时，网表与 BOM 每次都可能不同，人工核对几百个器件不现实。
- 官方灵感库第 2 项「AI 辅助工程改版」明确要求输出完整 ECO 变更记录，但缺少独立的审查工具。
- 现有开源项目（easyeda-agent、easyeda-cli-skill）聚焦"从零画板"和"驱动 CLI"，不做版本对比。

## 核心能力（MCP 工具）

| 工具 | 输入 | 输出 |
|---|---|---|
| `diff_projects` | 旧工程目录 + 新工程目录 | 器件增删改、网络变化、层变化、属性变更的 JSON 报告 |
| `check_high_risk` | diff 结果 | 高风险变更列表（电源网络断开、去耦删除、关键器件消失等） |
| `explain_change` | 单条变更 | 面向工程师的自然语言解释与复查建议（可选接入豆包大模型增强，未配置时自动降级为规则解释） |

## 技术原理

`.eprj3` 是嘉立创EDA专业版的**文件夹工程格式**，本质是 JSON / 纯文本，每行一条记录：

```
{"type":"COMPONENT","ticket":3,"id":"a1b2..."}||{"partId":"...","x":400,"y":610}| 
```

`.esch2` / `.epcb2` / `.epan2` 共用该记录格式，按 `DOCHEAD` 分段。项目直接静态解析这些文件，提取 `COMPONENT` / `ATTR` / `WIRE` / `LINE` / `NET` / `PAD_NET` / `LAYER` / `RULE` 等记录，构建工程指纹后做结构化比对。

**不依赖预设结果、不依赖假数据**——全部来自真实工程文件。可选通过 `lceda-pro` CLI 读取编辑器实时数据作为增强。

### 可选大模型增强

`explain_change` 支持接入 OpenAI 兼容接口做自然语言解释（已用**火山引擎方舟 / 豆包 `doubao-seed-2-0-mini-260428`** 实测）。零第三方依赖，仅用标准库 `urllib`。

```bash
export EDA_DIFF_LLM_KEY=<你的APIKey>          # 只从环境变量读，不写入任何文件
export EDA_DIFF_LLM_MODEL=doubao-seed-2-0-mini-260428
python -m eda_diff.cli provider               # 查看接入状态（不打印 key）
```

未配置 key 或调用失败时自动降级到内置规则解释，**核心 diff 功能完全不受影响**。key 不入库、不落盘、不打印。

## 快速开始

```bash
pip install -e .
python -m eda_diff.cli diff tests/fixtures/case1_old tests/fixtures/case1_new
python -m eda_diff.cli risk tests/fixtures/case1_old tests/fixtures/case1_new --format markdown
```

MCP Server：

```bash
python -m eda_diff.server
```

## 测试案例

详见 [docs/测试案例设计.md](docs/测试案例设计.md)。三个案例覆盖：无害改版 / 有害改版 / 大版本迁移。

| 案例 | 运行命令 | 预期结果 |
|---|---|---|
| case1 无害改版 | `python -m eda_diff.cli risk tests/fixtures/case1_old tests/fixtures/case1_new` | 检出 R1 值变更 + TP1 新增，风险等级 **CLEAN**，无误报 |
| case2 有害改版 | `python -m eda_diff.cli risk tests/fixtures/case2_old tests/fixtures/case2_new --format markdown` | 检出 C3 删除，命中 **HIGH / DECOUPLING_REMOVED** |
| case3 大版本迁移 | `python -m eda_diff.cli risk tests/fixtures/case3_old tests/fixtures/case3_new` | 检出主控型号变更 + 25 增 6 删 + 叠层 2→4，命中 **MEDIUM / STACKUP_CHANGED** |

安装步骤见上方「快速开始」。全部案例可用 `python -m unittest discover -s tests -v` 一键回归（当前 8 项通过）。

### 模型接入验证记录

按赛事「提交什么」要求，列出已实测通过的厂商、模型、样例与命令：

| 项目 | 内容 |
|---|---|
| 厂商 | 火山引擎方舟（Volcengine Ark） |
| 模型名称及版本 | `doubao-seed-2-0-mini-260428` |
| 测试样例 | 变更 `{"kind":"component_removed","target":"C3","severity":"high","detail":{"value":"100nF"}}` |
| 运行命令 | `EDA_DIFF_LLM_KEY=<key> PYTHONPATH=src python -c "from eda_diff.server import call_tool; print(call_tool('explain_change',{'change':{'kind':'component_removed','target':'C3','severity':'high','detail':{'value':'100nF'}}}))"` |
| 预期结果 | 输出人话解释「删除去耦电容C3，属高风险操作……建议复查是否为有意降本」，并标注 `[解释来源: 火山引擎方舟 / 豆包 / doubao-seed-2-0-mini-260428]` |
| 降级验证 | 不设 `EDA_DIFF_LLM_KEY` 时自动输出内置规则解释，核心功能零依赖可用 |
| 换模型兼容性验证 | 将 `EDA_DIFF_LLM_MODEL` 改为其它模型名（含不可用的模型名）后，`explain_change` 自动降级为规则解释，**工具仍正常运行、不报错**。模型通过环境变量切换，换厂商只需改 `EDA_DIFF_LLM_BASE` / `EDA_DIFF_LLM_MODEL`，无需改代码，符合 FAQ 第 7 条"更换模型后作品仍能实际运行并保持可用效果" |

### 真实工程验证

`tests/fixtures/real/` 下的工程对是通过 `lceda-pro` CLI 实际创建、修改并落盘的
`.eprj3` 工程（JLCEDA Pro 4.1.123），不是手工构造的假数据。

```bash
# 无害改版
python -m eda_diff.cli risk tests/fixtures/real/case1_old tests/fixtures/real/case1_new
# 有害改版（核心演示）
python -m eda_diff.cli risk tests/fixtures/real/case2_old tests/fixtures/real/case2_new --format markdown
```

实测结果：
- case1：正确检出 R1 由 1kΩ 改为 2.2kΩ、新增 R2（10kΩ），风险等级 CLEAN。
- case2：删除去耦电容 C3（100nF）后，命中高危 `DECOUPLING_REMOVED`，风险等级 HIGH。

## 演示视频

**已发布演示视频（抖音）**：https://www.douyin.com/video/7716423801919156900 （短链 https://v.douyin.com/BkXaT8nxsLQ/ ，作者 @yumi），标题含参赛话题，可直接填进提交表单的「项目演示视频」栏。

成片见 `docs/demo.mp4`（约 34 秒，1600×1130，已烧录中文字幕 + 中文旁白）——**嘉立创 EDA 界面 + 终端同屏真实录屏**：上半屏是 EDA 专业版里打开的真实 `.eprj3` 原理图，下半屏终端逐条敲命令。能看到完整因果链：`rec_eda_action.py list` 列出 U1/R1/C3 → `delete-c3` 通过 `lceda-pro invoke` 删除去耦电容，**上方原理图里 C3 符号当场消失** → `save` 落盘 → `eda_diff.cli risk` 命中 `DECOUPLING_REMOVED` 高危告警（器件 3→2）→ 豆包模型解释 → 8 项测试 OK。全部为真实屏幕像素录制，非渲染、非摆拍。

- **推荐发平台**：`docs/demo_full.mp4`（约 95 秒，1600×1130，3.8MB）= 34 秒 EDA 同屏版 + 2 秒过渡说明卡 + 58 秒终端完整流程（含拔 key 自动降级），两段原字幕都保留；由 `python scripts/make_full_video.py` 拼接。短版 `demo.mp4` 保留作快速版。
- **字幕 + 旁白**：`python scripts/add_subtitles.py` 用 ffmpeg/libass 把中文字幕烧进新增的底部黑条（不遮挡 EDA 原理图和终端输出），风险码黄色高亮，片尾带参赛话题与仓库地址；`python scripts/add_narration.py --local` 再按画面时间轴混入中文语音解说（本机 Microsoft Huihui，离线可复现；代理可用时去掉 `--local` 用 edge-tts 神经语音），视频流不重编码。原始无声录屏备份在 `.cache/raw/`（不入库）。
- 复现：`python scripts/record_gui.py`（需先 `lceda-pro open --path <工程>` 打开可见窗口、关闭版本弹窗，并把 session id 写入 `.rec_session`；依赖 pyautogui + ffmpeg），再执行 `python scripts/add_subtitles.py`。
- 备选：纯终端版见 `docs/demo_terminal.mp4`（58 秒，1600×1110，同样带字幕），仅命令行无 EDA 画面，可用 `python scripts/record_live.py` 复现；其中显式演示了拔掉 key 后自动降级。

录制脚本与发布说明见 [docs/演示视频脚本.md](docs/演示视频脚本.md)，含分镜表、字幕文案与话题发布要求。视频已在抖音发布，片尾字幕原样带 `#嘉立创EDA AI生态热身赛`；标题/简介请以页面现状为准。

## 目标验收表

详见 [docs/目标验收表.md](docs/目标验收表.md)。

## 参赛信息

- 赛道：工具生态赛道
- 报名时间：2026-12-03 — 2027-02-12
- 统一参赛话题（官方两处文案不一致，**两处均完整保留以通过核验**）：
  - `#嘉立创EDA AI生态热身赛`（活动页提交区，标注必填、带一键复制）
  - `#嘉立创EDA CLI API AI硬件开发工具生态热身赛`（灵感库）

#嘉立创EDA AI生态热身赛 #嘉立创EDA CLI API AI硬件开发工具生态热身赛
