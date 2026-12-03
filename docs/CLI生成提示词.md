# 用 CLI 生成真实测试工程（需要本机客户端）

`tests/fixtures/` 里的工程是格式正确的精简 fixture，用于离线单元测试。为了让评审看到**真实工程接入**，请用你本机的嘉立创EDA专业版 CLI 生成三对真实工程，替换或补充 fixture。

## 前置条件

1. 安装嘉立创EDA专业版桌面客户端 v4.1.70+：https://lceda.cn/page/download
2. 打开一次客户端窗口，确认 `lceda-pro doctor` 返回 `connected: true`
3. 建一个纯英文短路径目录，例如 `C:/eda-diff-real`

## 准备提示词（先发给 AI Agent）

```
请协助我通过嘉立创EDA专业版客户端的命令行（lceda-pro）完成设计任务：
1. 严格遵循 https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md 中的步骤执行；
2. 动手前先通过 lceda-pro doctor 确认端点连接状态，并向我确认工程名称；
3. 关键命令执行后检查返回值的 ok 字段与磁盘产物，完成后汇报工程目录与会话关闭情况。
```

## 三对工程的生成提示词

### case1：无害改版

```
用 lceda-pro 创建一个名为 case1-old 的工程：一个 5V 供电的 LED 指示灯电路，
R1 限流电阻用 1kΩ（立创编号 C21190），LED 用 0402 红色，加 USB-C 供电口，
双层板。保存后，再复制一份工程目录改名为 case1-new，
在其中把 R1 改成 2.2kΩ（C25804），并新增一个测试点 TP1 接到 LED 阳极。
两个工程都要保存并检查 DRC。
```

### case2：有害改版（核心案例）

```
用 lceda-pro 创建工程 case2-old：CH32V203C8T6 最小系统，
U1 的 VDD 由 3V3 网络供电，VDD 与 GND 之间放一颗 100nF 去耦电容 C3，
四层板（L1 信号 / In1 GND / In2 3V3 / L4 信号），保存。
再复制为 case2-new，在其中删除 C3，并断开 U1.VDD 与 3V3 网络的连接
（保留 C3.1 在 3V3 中即可）。两个工程都要保存。
```

### case3：大版本迁移

```
用 lceda-pro 创建工程 case3-old：CH32V203C8T6 主控 + 40 个电阻电容，
双层板，18 个网络，保存。
再复制为 case3-new：主控换成 CH32V203C6T6，删除 6 个电阻，
新增 25 个测试点，改成四层板（L1 / In1 GND / In2 5V / L4），
网络扩到 24 个，保存。
```

## 验证

生成完成后：

```bash
python -m eda_diff.cli inspect <工程目录>
python -m eda_diff.cli risk tests/fixtures/case2_old tests/fixtures/case2_new --format markdown
```

把三对真实工程放进 `tests/fixtures/real/`，并在 README 中说明它们来自 CLI 实际生成。
