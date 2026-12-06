# 可选外部引擎：备课、施测与复习的边界

核验日期：2026-12-06（Asia/Shanghai）。1.4.0 已接入 **NGSL 完整词表抽样测量、完整 VST14 导入与计分、FFmpeg/Flite 实际音视频生成**；1.3.1 的 wordfreq 3.1.1 本地材料词频审查继续保留。词汇测量的实际源验证、适用范围、题本许可和开源候选取舍见[词汇测量](VOCABULARY_MEASUREMENT.md)。下方四项表保留对较通用基础工具的核查，不能把 wordfreq 当作个人词汇量引擎。

## 1.4.0 已执行的接入

| 能力 | 实际外部基础 | 可交付结果 |
|---|---|---|
| 基础常用词数量 | [NGSL 1.2 官方词表及释义](https://www.newgeneralservicelist.com/new-general-service-list)，2,809 个有排名核心词元，CC BY-SA 4.0 | 冻结分层随机样本、保留首答、教师意义评分、指定词表内数量及抽样范围；开发性测量，不冒称标准化考试。 |
| 书面接受性词族数量 | [Nation VST](https://www.wgtn.ac.nz/lals/resources/paul-nations-resources/vocabulary-tests)及 [LexTutor 完整数字卷](https://www.lextutor.ca/tests/vst/) | 实际导入并核验完整 140 题，按原卷正确数 × 100；严格固定已审校题本摘要，私人保留整卷，公开仓库提供导入器。 |
| 教学声音与字幕视频 | [FFmpeg 的 Flite 过滤器](https://ffmpeg.org/ffmpeg-filters.html#flite)、音视频编码与字幕封装 | 已生成旅行、办公室及学术三个原创示例，随技能可离线提取；支持按新目标的原创讲解生成 WAV、MP4、VTT 和教学页。新生成需运行宿主具有所需过滤器和编码器。 |

实际媒体文件已检查音轨、画轨、时长、数据和摘要；这些程序检查不替代教师听音、学习者设备播放和教学适切性审查。无执行环境的 Chat 可读取两份预抽样词汇题本与准确区间表；不能虚构运行 Python。外部开源程序、研究题本和词表分别遵守各自许可。

GitHub 星数只说明项目受到关注，不能证明词汇测量有效、课程适合某人，或所有运行宿主均可部署。下列精确星数来自当天 GitHub 官方仓库 API；维护日期为 API 的 `pushed_at` 换算上海时区，表示仓库最近推送，并非正式版本发布日期。

## 四项候选核验

| 项目 | 星数／最近推送 | 用途与测量边界 | 许可、体量和依赖 | 本轮决定 |
|---|---|---|---|---|
| [wordfreq](https://github.com/rspeer/wordfreq) | 1,778；2025-01-05 | 用语料频率排序材料中的词形，帮助教师筛选须检查的表达；语料常见程度不是个人认识程度 | 代码 Apache-2.0；数据有 CC BY-SA 4.0 及来源署名要求。PyPI 3.1.1 wheel 56.8 MB，Python ≥3.8，另需 ftfy、langcodes、locate、msgpack、regex；英语用途不需额外 CJK 分词包 | **接入可选只读工具**，固定 3.1.1。数据约截至 2021 年，不把它当实时专业术语库 |
| [jsPsych](https://github.com/jspsych/jsPsych) | 1,246；2026-11-15 | 浏览器实验／施测框架，可呈现文字、音频、题目并记录原始反应；框架本身不提供获验证的 VST/VLT 题库或 CEFR 标定 | MIT。核对的核心包源版本 8.4.0；JavaScript 核心加按需插件，无模型权重；核心声明 auto-bind、random-words、seedrandom、type-fest 等依赖。实际体积依所选插件而变，本轮未安装测量 | **暂缓接入**。需要独立词汇测评界面时再用，先确定授权、题本版本与施测规格 |
| [py-fsrs](https://github.com/open-spaced-repetition/py-fsrs) | 544；2026-11-29 | 根据复习反应安排下一次复习；预测记忆保持不等于职业任务掌握，也不能生成词汇量或 CEFR 等级 | MIT。6.3.4 wheel 23.0 kB，Python ≥3.10，基础依赖 typing-extensions；优化器额外需要 torch、numpy、pandas、tqdm | **暂缓接入**。已有复习机制先保持稳定；将来只对学习条目的复习建议做可回放适配 |
| [Kokoro](https://github.com/hexgrad/kokoro) | 10,616；2025-08-07 | 本地合成词句示范、分段音频和语速变体；TTS 不是发音测评器，也不自动证明音频难度或职业事实正确 | 库和官方模型 Apache-2.0。0.9.4 wheel 32.6 kB，但模型权重约 327 MB，另有声音文件及 torch、transformers、misaki、huggingface_hub 等依赖；英语回退涉及 espeak-ng，需检查其自身许可 | **作为音频备选，尚未接入**。先验收现有音频链路；必要时在可承载模型的宿主隔离试用，不假定每个宿主都支持 |

元数据来源：[wordfreq API](https://api.github.com/repos/rspeer/wordfreq)、[jsPsych API](https://api.github.com/repos/jspsych/jsPsych)、[py-fsrs API](https://api.github.com/repos/open-spaced-repetition/py-fsrs)、[Kokoro API](https://api.github.com/repos/hexgrad/kokoro)。星数会变化。

依赖与发布文件来源：[wordfreq PyPI](https://pypi.org/project/wordfreq/3.1.1/)、[jsPsych package.json](https://github.com/jspsych/jsPsych/blob/main/packages/jspsych/package.json)、[fsrs PyPI](https://pypi.org/project/fsrs/)、[fsrs pyproject](https://github.com/open-spaced-repetition/py-fsrs/blob/main/pyproject.toml)、[Kokoro PyPI](https://pypi.org/project/kokoro/0.9.4/)、[Kokoro pyproject](https://github.com/hexgrad/kokoro/blob/main/pyproject.toml)、[官方权重文件](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/kokoro-v1_0.pth)。wheel 大小不是包含全部依赖的安装后体积。

## 已交付：只读材料词频审查

入口为 `tools/material_lexical_audit.py`。输入是本地 UTF-8 英文文本或标准输入；输出是标准输出中的 JSON。工具不遍历档案、不修改输入、不写学习记录、不调用网络、不自动安装依赖。它不属于 Gemini 技能的 canonical 源文件，也不增加主包依赖。

工具使用固定版本的 `wordfreq.tokenize`，统计小写化后的词元与不同词形，并按语料 Zipf 频率从低到高排序。同频率时先列材料中出现次数多的，再按词形排序。`--limit` 只限制教师复核候选的数量，不是科学掌握阈值；完整排序仍保留。

输出含引擎版本、分词器、输入文本 SHA-256 和限制说明。频率为 0 时标记“未收录或低于词表截断”，不称该学员不认识。重复次数仅描述本文；词形计数没有做 lemma 或词族归并。数字、纯标点不计入词语计数，排除的非词语 token 数单列；金额、日期、缩略语、短语含义和专业用法仍须人工审查。工具拒绝空文本和含非拉丁文字的材料，但不自动区分英语与其他拉丁文字语言，调用者须输入英文段落。

**不能输出或推断：**个人已知词、个人词汇量、学习者已知词覆盖率、词族总量、CEFR 等级、教材适配保证。一个词在通用语料里常见，也可能对学员陌生；低频词可能恰是学员熟悉的专业词。教师应结合已有作答，决定是否预教、如何解释及是否降低材料负担。

### 可选本地安装与使用

`--help` 使用 Python 标准库即可运行：

```bash
python3 tools/material_lexical_audit.py --help
```

如运行宿主允许安装软件，可由操作者明确选择独立环境。以下是手动部署示例，工具自身不会执行：

```bash
python3 -m venv .venv-lexical
.venv-lexical/bin/python -m pip install 'wordfreq==3.1.1'
.venv-lexical/bin/python tools/material_lexical_audit.py --input lesson.txt --limit 8
```

Windows 应使用该虚拟环境的 `Scripts/python.exe`。没有安装权限、无法取得依赖或宿主不支持 Python 时，应报告此可选引擎不可用；已有教学可以继续。缺少依赖、版本不符或输入不合要求时，本工具退出码为 2，标准错误给出结构化原因，标准输出不生成频率结果。

### 真实引擎验证的虚构示例

2026-12-06 使用隔离 Python 环境与实际 `wordfreq==3.1.1` 运行；以下办公短文专为公开示例新写，不取自私人课程或答卷。

```bash
.venv-lexical/bin/python tools/material_lexical_audit.py --input - --limit 3 <<'TEXT'
Please send the revised schedule. Please confirm the meeting time.
TEXT
```

实测结果节选：

```json
{
  "report_type": "material_lexical_audit",
  "purpose": "teacher_material_preparation",
  "not_a_learner_assessment": true,
  "learner_proficiency_inferred": false,
  "input_sha256": "b2ade8165335d196e3eacf8a14627327d0ccc3f435bdf89651d329fc4b64885c",
  "engine": {
    "name": "wordfreq",
    "version": "3.1.1",
    "language": "en",
    "wordlist": "best",
    "metric": "Zipf corpus frequency",
    "tokenizer": "wordfreq.tokenize",
    "automatic_language_detection": false
  },
  "counts": {
    "word_tokens": 10,
    "distinct_word_forms": 8,
    "excluded_nonword_tokens": 0
  },
  "teacher_review_candidates": [
    {"word_form": "revised", "occurrences": 1, "zipf_frequency": 4.14, "frequency_status": "corpus_estimate"},
    {"word_form": "confirm", "occurrences": 1, "zipf_frequency": 4.4, "frequency_status": "corpus_estimate"},
    {"word_form": "schedule", "occurrences": 1, "zipf_frequency": 4.67, "frequency_status": "corpus_estimate"}
  ]
}
```

这只说明在该材料中，前三个候选的通用语料频率相对较低，供教师检查，不说明学员只认识 5 个词或需要背诵这 3 个词。

验证命令：

```bash
.venv-lexical/bin/python -m unittest discover -s tests -p test_material_lexical_audit.py -v
```

本轮 9 项通过，包括依赖缺失时不造结果、版本不符、空文本、非拉丁文字、重复与标点、数字排除、原文件与相邻文件不变、输出不推断个人能力。无可选依赖的默认环境仍能运行边界测试，3 项真实引擎测试会明确跳过。

## 正式词汇诊断仍需测量方法

需要补充词汇诊断时，先选择适合学员与目的的正式工具、版本和题量，再选择施测界面。[Nation 官方资源](https://www.wgtn.ac.nz/lals/resources/paul-nations-resources/vocabulary-tests)建议较低词汇水平的 EFL 学习者优先考虑 Vocabulary Levels Test；[Updated VLT 原论文](https://www.victoria.ac.nz/__data/assets/pdf_file/0004/1710697/Webb-Sasao-Ballance-2017.pdf)按频率层解释知识，不能把分段成绩说成总词汇量。[VST 规格](https://www.wgtn.ac.nz/lals/media/files/2012/november/vocabulary-size-test-information-and-specifications.pdf)衡量书面接受性词族规模；版本、抽样、猜测及施测条件均影响解释。

本轮不从现有初测追算词汇量，不复制测试题库，也不把初测重做一遍。后续补诊须核对题本授权与使用条件，保留原题本、原始反应和计量单位；结果追加到原有档案。jsPsych 可以帮助规范呈现与保存，但更换为浏览器界面或自行删减题目不能自动继承原工具效度。CEFR 等级仍依能力描述与适当验证，而不是词频或词数硬换算。

## 许可、费用与本地数据

- wordfreq 代码见 [LICENSE.txt](https://github.com/rspeer/wordfreq/blob/master/LICENSE.txt)，数据与来源署名见 [NOTICE.md](https://github.com/rspeer/wordfreq/blob/master/NOTICE.md)，数据停止更新说明见 [SUNSET.md](https://github.com/rspeer/wordfreq/blob/master/SUNSET.md)。使用时应保留 Robyn Speer、SUBTLEX 作者及其他来源的要求。本仓适配器不复制词频数据库；若另行再分发数据库，须继续满足数据许可。
- 四个项目均可用于本地部署而不强制购买订阅；下载、存储、算力和维护仍有成本。本轮工具运行时只做本地查询。安装过程会访问包源；不能把包源下载与上传学习材料混为一谈。
- [jsPsych 文档](https://www.jspsych.org/v8/overview/running-experiments/)说明数据首先存于浏览器内存；持久化必须另设。若将来采用本地界面，应接回现有私有存档链路，不能误把公开实验托管或公开 OSF 数据服务设为默认。
- py-fsrs 的轻量调度可本地执行；优化器额外依赖与复习日志处理须另核。复习计划不能改变已冻结的测评分数、正式保持验证窗口或既有事实。
- Kokoro 应从[官方模型页](https://huggingface.co/hexgrad/Kokoro-82M)取得固定权重并验证播放。模型可本地推理不等于已经完成离线配置；须预备权重与依赖、确认运行时没有远程回退。若改用云端 TTS，文本传输目的地与费用应按具体服务另行说明。除已验证的本地 wordfreq 外，后三项候选本轮未部署；本轮没有向候选项目的远程服务上传学习材料。
