# 词汇日报 · The Daily Lexicon

免费、开源、离线的英语背词程序，支持Windows与安卓。界面采用报头、分栏、细版线与衬线字。

项目已结束试用阶段，进入 **1.0正式版开发**。当前源码版本为`1.0.0-dev.7`，继续支持已有学习档案。正式发行前的工作与验收条件见[1.0开发任务书](docs/1.0开发任务书.md)。

[源码](https://github.com/AliothChen555-star/daily-lexicon) · [程序许可](LICENSE) · [内容许可](content/LICENSE.md) · [验证记录](docs/验证记录.md) · [开发代理指南](AGENTS.md)

[![源码与词包检查](https://github.com/AliothChen555-star/daily-lexicon/actions/workflows/ci.yml/badge.svg)](https://github.com/AliothChen555-star/daily-lexicon/actions/workflows/ci.yml)

![学习界面](docs/previews/desktop.png)

本版保留 8,381 个词卡编号，修订 1,077 张卡，重制 1,657 段离线发音。7 个存疑拼写均有核查依据。已完成全库逐卡机器检查，尚待署名人工审校与平台验收。详见[词库修订](docs/词库修订-0.7.2.md)、[逐卡结果](docs/verification/0.7.2-card-screen.tsv)和[范围复核](docs/范围复核.md)。

## 当前功能

- 默认每日30个课程词，可设5至100词；未完成词次日优先，到期复习另计。
- 按语义完整读一遍，再按词根与词族完整读一遍，最后全量乱序；乱序可重复多轮。
- 翻卡与四档自评，FSRS-6复习，撤销、搜索、三级语义筛选、收藏、笔记和学习档案。
- 全库共8,381张词卡、25,143段离线发音。
- 37个主题、136个场景和550个概念。可按三级目录筛选。词库和词根索引均可分页浏览。
- 设备本地保存。支持 JSON 文件备份、局域网手动传送与导入前恢复副本，兼容旧档案。
- SQLite词卡数据库、本机校审工作台、内容变更后重审和正式发行检查。

## 使用 dev.7 开发构建

本地交付目录为 `release/`。安装前核对同目录的 SHA-256 清单。升级或换设备前，先在“学习档案”中导出备份，并保存到应用之外。

Windows解压`词汇日报-1.0.0-dev.7-Windows-x64.zip`，打开其中的`词汇日报.exe`。适用Windows10/11的64位电脑，保留同一文件夹的全部文件，无需开发工具。

安卓安装`词汇日报-1.0.0-dev.7-Android.apk`。最低Android8.0，需较新的Android System WebView。本包使用开发签名，仍待实体设备验证。若系统提示签名不匹配，请保留旧应用和数据，先确认备份能恢复。

学习日按北京时间划分。首次使用第二台设备时，先导入同一份备份。多台设备分别学习后，交替传送最新备份完成合并。程序不会在后台自动交换档案。

### 局域网传送

1. 在同一局域网内，两端打开“学习设置”里的“局域网传送”。发送端生成邀请，通过可信渠道把邀请复制给接收端。
2. 接收端粘贴邀请并生成应答。发送端粘贴应答并连接。配对信息含局域网地址，五分钟内有效，请勿公开。
3. 当面核对两屏数字。只有数字一致时才点发送。接收端核对摘要后点“确认导入”。同档案合并学习记录，异档案替换前保存恢复副本。若两端各有新记录，先在接收端合并，再反向传回。
4. 配对需要设备支持 WebRTC 数据通道和本地网络互通。出现超时、网络隔离或系统不支持时，仍可使用 JSON 文件。备份上限为 64 MiB、25 万条学习事件。

## 从旧版升级

本次程序为 1.0.0-dev.7，内容修订为 0.7.2，课程范围沿用 0.7.0。从 dev.6 升级后保留已有轮次的顺序，新开语义轮采用修订目录。

- 从dev.4升级时，原语义轮在末尾追加新词，当天计划、评分、复习、收藏和笔记可继续使用。旧词根或乱序轮完成原910词后，再进入8,381词语义轮。
- 从更早的版本升级也保留相应旧范围和记录，语义轮追加缺少的新词。当天不额外发放课程。
- 仅修订正文、课程词目不变时，不重开或重排已有课程。备份继续使用v2，分别记录课程范围和正文修订。
- 可导入旧版备份；导入8,381词范围的新备份需要支持该词库的版本，两台设备请先同时升级。

## 词库制作与校审

已提取考试院2016年修订版大纲的129页词表，两种文字序列逐页对齐。索引保留5,377个物理词目行、2,519个附列单元格，保留星号、同形词目、变体及页码。原书公布的5,418词目与2,551附列计数另行记录，计数口径与变体仍待裁定。

固定索引有 8,375 个暂定目标键。8,368 个键已有同名卡，另保留 13 张扩展卡。6 个疑似误展开按核实的教学拼写归入已有卡，`connexion` 可检索到 `connection`。只见于参考标签的 `cance` 暂不单独制卡。原索引保留七个原键，正式范围仍须署名裁定。见[七项核查依据](content/scope/spelling-findings.json)。

当前参考层级为基础3,721词、四级3,041词、六级1,606词、扩展13词。附列形式的级别按所在行推定，工作台保留完整依据。已有0张词卡通过逐项人工校审。

完整来源、提取校验和口径见[官方词表核对报告](content/reports/official-scope.md)，逐词差异见`content/reports/scope-comparison.tsv`。原始PDF不随仓库再分发；仅保存拼写、级别符号和定位事实。ECDICT仅采用拼写及标签，固定提交、原始校验值与MIT许可继续保留。

本机启动校审工作台：

```powershell
npm ci
npm run content:build
npm run editorial
# 默认打开 http://127.0.0.1:4175
# 当系统保留此端口时，可运行 npm run editorial -- --port 34175
```

![校审工作台](docs/previews/editorial-desktop.png)

工作台支持目标／仅参考与扩展／全部索引筛选，可查看官方原页与词目或附列角色；支持搜索、分页及待制作／待校审／已通过／需修改／待重审筛选。可核对完整词卡、听取三段音频、勾选六项校审、填写署名与依据，保存至`content/reviews.json`。正文、原稿、语义位置、构词说明、来源或实际音频变更后，原通过记录失效。此工作台仅本机访问，不读取学习档案，也不调用收费接口。自动测试仅在临时目录写入虚构审核数据。

源索引记录212个变体单元、84个多行词目拼写及可疑原文观察，均保留待裁定。提取通过不会标为人工审核通过。

修改词卡原稿后，重新运行内容构建；更改合成文本、音素或口音后，在隔离目录重制对应片段，校对语音清单、文件与原稿后再替换旧录音。已有通过记录不会自动转移到修改后的内容。结构检查不会自动标记人工通过。

## 正式发行检查

```powershell
npm run release:check
```

该命令重新生成词包、校对报告与数据库，检查正式范围、覆盖、差异词、参考层级、有效人工校审、原稿一致性、音频、结构报告、当前安装包验证及签名分发。未完成时返回退出码2并列出待办。当前明确未满足1.0正式发行条件；开发构建仍可使用。`create-delivery.py`在1.0及以上稳定版本打包前强制执行相同检查。

## 开发与构建

应用使用React与TypeScript，Windows使用Electron，安卓使用Capacitor。学习事件与个人内容保存在IndexedDB；内容流水线生成SQLite查询库和同版本JSON离线快照，校审工作台直接查询SQLite，学习界面使用JSON快照。数据库与快照的内容校验值及全部词卡由测试核对，学习档案独立管理。

需要Node.js24、npm与Python3.12（内容工具只依赖标准库）。安卓构建另需JDK21、Android SDK36。

```powershell
npm ci
npm run content:build
npm test
npm run build
npm run test:ui
npm run dev
npm run package:windows
npm run android:sync
# 使用已配置的工具目录：
./scripts/build-android.ps1 -BuildType Debug
python -X utf8 scripts/create-delivery.py
```

也可在`android/local.properties`配置`sdk.dir`，设置`JAVA_HOME`、`ANDROID_HOME`后在`android`目录运行`./gradlew.bat assembleDebug`。APK输出为`android/app/build/outputs/apk/debug/app-debug.apk`。Windows与界面测试使用隔离档案；学习界面与校审测试服务端口分别为34173和34176，自动建立临时词库。

## 内容工程

| 路径 | 用途 |
| --- | --- |
| `content/editorial/*.tsv` | 原创词卡，每行9列，以竖线分隔 |
| `content/semantic.json` | 主题、场景、概念及语义顺序 |
| `content/groups-*.json` | 现代词族和独立词说明 |
| `content/batches` / `content/catalogs` | 编辑批次来源、历史词目快照 |
| `content/scope/cet2016-*` / `study-*` | 官方词目事实、目标范围与固定来源 |
| `content/pack.json` | 内容修订、课程范围、数量与许可 |
| `content/reviews.json` | 与内容指纹绑定的校审历史 |
| `content/release-policy.json` | 范围裁定、平台验收与发行依据 |
| `public/lexicon.sqlite` | 候选、词卡、搭配、例句、词形、语义、构词与校审数据库 |
| `src/data/content.json` | 客户端离线快照 |
| `public/audio` | 2,730段WAV、22,413段Ogg Opus及文本、音素、时长、校验值清单 |
| `scripts/content_core.py` | 校审、数据库生成与正式发行检查 |
| `editorial` | 独立校审工作台，不进入日常学习导航 |

重提取官方索引时，安装`requirements-scope.txt`中的可选开源开发工具，运行`python scripts/prepare-official-scope.py --pdf <原始PDF> --refresh-cache`。输入必须匹配已登记的SHA-256；普通构建与运行只读取已提交的事实索引，不需要PDF工具或重新下载原PDF。`npm run content:build`会重新合并范围、生成快照并更新数据库。

本批词目、构词参考与读音抽查记录见 [0.7.0选词批次](content/batches/0.7.0.json)。离线音频已包含在源码中。重新合成需要`requirements-audio.txt`中的开源工具和`en_US-ljspeech-medium`模型，Ogg Opus还需要带libopus的FFmpeg。可运行`scripts/download-voice.py`、`scripts/generate-audio.py`。模型和工具来源见`content/audio-provenance.json`；合成有随机性，清单保存实际输出的校验值。

## 开源许可

程序GPL-3.0-only；原创词卡、例句、图标及合成音频CC BY-SA4.0；Newsreader与Noto Serif SC字体OFL-1.1。Piper工具GPL-3.0，LJSpeech训练数据依模型卡声明为公共领域。依赖及许可见[第三方声明](THIRD_PARTY_NOTICES.md)和`public/licenses`。

不加入广告、收费接口、题库或语法教学。正式版后续开发以完整词库、可靠离线学习、跨设备使用和可追溯内容为重点。
