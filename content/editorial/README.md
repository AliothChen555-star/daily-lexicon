# 正式版开发的词卡来源与校审状态

现有8,381张词卡。0.7批次追加7,471张，保留原910张词卡的标识、来源版本与课程顺序。新增释义、搭配及例句作为项目原创草稿维护，许可见[LICENSE.md](../LICENSE.md)。

每项大纲定位、参照来源和7个原键见[0.7.0批次](../batches/0.7.0.json)。编写使用本机模型辅助、专项原稿和抽查。工作台保存逐项人工校审证据。

参考级别结合官方词形索引与基础标签，目前为基础3,721词、四级3,041词、六级1,606词、扩展13词。原始索引保留附列、异拼和同形分列记录。

音标采用美音参考写法。live、use、house、frequent、coordinate、legitimate、graduate、subject等同形异音或词性相关读音，在词形栏提示其他读法；生成工具为重点词设置主词性发音。代词I始终大写显示，稳定标识和音频路径仍为小写dl-i、audio/i.wav。0.5批次采用美音音素规则，并对 excerpt、convict、affiliate、refund 的主词性读音作单独设置。0.6批次沿用美音音素规则。console 的单词发音按动词读法合成，trauma、spectator 等词在词形栏提供读音变体。0.7新增22,413段发音采用Ogg Opus，均以美语音素设置合成。完整人工校听仍待进行。

当前目标范围外的13张扩展卡在`../reports/scope.md`公开列出；纳入正式必学范围前须裁定。拼写和分级候选与词卡正文分开管理，未复制ECDICT的释义、音标、例句或音频。

语义分类保存于`../semantic.json`。独立词可按语境置于同组，该分组不表示共同词源。science、scientific 和 scientist 可联系记忆，research、experiment 和 theory 各自归组；innovation与invent不因语义相近而归为同一词族。

修改原稿后，重新生成内容并运行校对报告。若修改例句文字，须重新制作对应音频并复核，不得只沿用旧WAV。校对清单位于`../reports/card-audit.tsv`，记录词条、层级、目录、分组、来源标签和缺项。

校审工作台通过npm run editorial启动。署名、六项核对结果与依据保存到../reviews.json，数据库及发行检查分别见../../public/lexicon.sqlite与../reports/release.json。应用1.0开发版使用独立内容修订0.7.2和课程范围0.7.0。词卡修订、归类方法和读音复核见[0.7.2 记录](../../docs/词库修订-0.7.2.md)。

完整来源与待裁定范围见../reports/official-scope.md。212个变体单元和原文观察需先核对，再决定展示与成卡方式，不把机械展开直接视为正确义项。

七项拼写结论见[核查依据](../scope/spelling-findings.json)。全库机器检查逐卡记录在[0.7.2 表格](../../docs/verification/0.7.2-card-screen.tsv)。执行 `python scripts/verify-card-screen.py` 可核对本版表格与重建词包、SQLite 的对应关系。表格不参与人工通过计数。
