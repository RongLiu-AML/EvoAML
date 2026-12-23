# EvoAML：演化反洗钱研究原型

[English](README.md) | [中文](README_zh.md)

**项目发起与维护：[Rong (Zoe) Liu](https://github.com/RongLiu-AML)**

EvoAML 是一个开源反洗钱研究原型，帮助分析人员查看交易主体之间的关系、
识别付款活动随时间的变化，并理解哪些线索值得进一步核查。

[原始仓库](https://github.com/RongLiu-AML/EvoAML) ·
[LinkedIn](https://www.linkedin.com/in/rong-zoe-liu/)

## 状态与范围

EvoAML 是一个早期研究与演示原型，用于探索交易数据中的图结构和时序信号。它不是生产级监控系统、经过验证的模型、监管级控制措施或申报系统。输出仅用于辅助调查排序，不能据此认定可疑活动、作出法律或合规结论，也不能自动决定是否提交可疑活动报告（SAR）。

采取任何行动前，必须由获得授权的合规专业人员复核源数据、支持证据、模型局限和适用法律。

## 当前实现

仓库当前提供：

1. 使用 NetworkX 有向图构建交易网络；
2. 使用度中心性、加权 PageRank 和交易次数规则进行图启发式排序；
3. 使用滑动窗口统计量和 z-score 阈值分析调用方提供的数值历史；
4. 生成汇总图分析与时序分析结果的演示文本；
5. 提供 Streamlit 演示界面以及基于合成数据或用户 CSV 的命令行示例。

当前未实现图神经网络、动态自注意力、经过训练或验证的风险模型、校准后的分数融合、标准 FinCEN SAR 表单、XML 申报导出、直接电子申报、案件管理或自动申报决策。

## 快速开始

请使用隔离的 Python 环境。`pyproject.toml` 是原型评估依赖的唯一真相源，但不是可复现的生产锁定文件。

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install .
evoaml analyze transactions.csv --min-amount 10000 --mode standard --output report.json
evoaml benchmark --seed 20261205
python3 examples/benchmark_demo.py
python3 -m streamlit run app.py
```

运行合成工作流示例：

```bash
python3 examples/workflow_demo.py
```

`evoaml benchmark` 与 `examples/benchmark_demo.py` 均运行带标签的确定性合成
AML 对比基准，输出 Precision@K、Recall@K、F1、各类型召回率和随机召回基线。
该基准仅用于算法回归比较；合成数据上的高指标不能证明真实环境、监管或生产有效性。

该示例使用固定随机种子，因此相同的仓库版本会生成稳定的合成值与输出。

## 输入契约

看板接受 CSV 交易数据，必需列为：

- `sender`（字符串）：来源实体标识；
- `receiver`（字符串）：目标实体标识；
- `amount`（数字）：交易金额。

可选列为：

- `sector`（字符串）：行业标签；
- `timestamp`（字符串）：交易时间戳。

```csv
sender,receiver,amount,sector,timestamp
Entity_001,Entity_002,50000,Energy,2024-01-15
Entity_003,Entity_001,25000,Finance,2024-01-16
```

共享的原型输入边界会拒绝空数据集、空实体标识、非有限或负数金额以及格式错误的 ISO-8601 时间戳。当前仍未定义重复记录处理、币种、时区规范化、模式版本和来源语义。

## 数据安全边界

- 仅使用合成数据，或已获明确授权并去标识化的数据。
- 不得向本原型上传生产客户数据、直接标识符、凭证、SAR 材料或其他敏感记录。
- 仓库尚未提供访问控制、加密、保留与删除策略、审计日志、租户隔离或安全密钥管理。
- `DataAnonymizer` 属于实验功能；调用方未显式传入 salt 或设置 `EVOAML_SALT` 时会拒绝执行哈希。salt 的存储、轮换和访问控制仍由调用方负责。
- 生成的文本以及控制台输出可能暴露输入值。仪表板会以固定公开消息替换意外异常文本，
  不通过错误显示回显输入路径、实体标识符、原始记录或解析细节。该措施不提供审计日志，
  也不代表本原型适合处理敏感数据或生产数据。

## 已知缺口与下一维护切片

M0-A 用于明确原型边界。M0-B 建立测试与安全基线，但不宣称完成分析或监管验证，内容包括：

- 使合成示例具备确定性；
- 为现有启发式管线添加单元测试和端到端冒烟测试；
- 对空实体、空数据集、非法金额和格式错误时间戳执行失败关闭；
- 为匿名化建立显式安全 salt 契约；
- 分离运行依赖与开发依赖；
- 增加 Python 3.11 与 3.12 持续集成检查。

安装开发/测试依赖并运行测试：

```bash
python3 -m pip install ".[dev]"
python3 -m pytest -q
```

安装后可使用标准 CLI 处理通过校验的 CSV/JSON 输入，或运行确定性合成基准：

```bash
evoaml analyze transactions.csv --min-amount 10000 --mode standard --output report.json
evoaml benchmark --seed 20261205
```

CLI 报告与仪表板下载内容仅用于调查支持，必须经过人工复核，不是合规结论或申报决定。

GNN、注意力模型、监管申报集成和生产加固均属于未来工作，必须另行制定契约、提供证据并接受独立审查。

## 文档

- [技术架构与边界](docs/evo_architecture.md)
- [M1 打包、安装与运行契约（英文）](docs/m1-packaging-contract.md)
- [M2 GNN 合成数据可行性契约（英文）](docs/m2-gnn-feasibility-contract.md)
- [开发阶段与实际状态](docs/planning/development_phases.md)
- [BSA/AMLA 研究映射](docs/bsa_amla_2020_mapping.md)

监管映射仅作为研究背景，不是法律合规、控制有效性或申报兼容性的证明。
