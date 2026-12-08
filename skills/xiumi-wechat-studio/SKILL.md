---
name: xiumi-wechat-studio
description: 在笺台工作室通过 xiumi-wechat MCP 处理公众号图文、秀米免费模板迁移、阶段改稿及手机明暗校样。适用于提供 JT 文稿号、RQ 请求号或秀米模板编号的编辑任务。
---

# 秀米图文编辑

对 JT 编号使用 read_manuscript，明确版本；对 RQ 编号先调用 read_edit_request，保留它绑定的起始版本与模板。新稿从用户提供的正文、封面和报名信息开始。

使用 search_xiumi_templates 查找与题材和图片数量匹配的免费模板，再用 fetch_xiumi_template 获取选中的模板。记录商品编号。对照 inspect_template 查看标题、正文、图组及卡片能承载的内容。

迁移已有稿件时，以目标模板的组件为骨架。对指定模板的修改请求，用 inspect_migration 清点原稿文字和配图，再用 migrate_template 将它们填入目标槽位。图少时选文字卡或日程模块。新稿可用 compose_article。核对原文的时间、联系方式、数字和图片，清除模板样本文字。

用 review_mobile_proof 查看整篇明暗校样，重点读首屏、章节交界、长段落和联系方式；用 render_article 输出指定手机宽度的长图。发现裁切、图框空白或层级混乱时，改后复查。首稿实验应先冻结原始产物并单独记录验收结果。

RQ 改稿以 finish_edit_request 提交独立版本。向用户报告 JT 编号、版本和校验结果。只有用户要求投递时才使用 save_wechat_draft，并以接口回执确认草稿状态。

自由选版时优先比较多套免费模板。按素材选择不同来源的封面、组图和图文卡，同篇统一字号、色彩和边距。相似连拍宜并排，低分辨率小图宜留作尾签。提交时逐屏阅读最终明暗长图，并核对原图数量、顺序与实际可见范围。分别记录自动检查和目视结论。
