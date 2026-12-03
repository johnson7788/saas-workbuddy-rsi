# 数据说明（med_ebm）

本目录是 `med_ebm` 基准随仓库分发的**规范化数据**，开箱即可跑，不需要联网下载。

## 文件

| 文件 | 行数 | 用途 | sha256 |
| --- | ---: | --- | --- |
| `med_ebm/dev.jsonl` | 500 | 搜索/开发（Meta-Harness 的 dev 反馈） | `2d55bc0a6fb3c4498f39fe56cb40273b8ef61d25a3551405a3b43602f3aa30af` |
| `med_ebm/test.jsonl` | 500 | held-out 最终评测（只评一次） | `a5c7d6f3cc4bb1c771730aa3751720cca7a762290703b66dbc13458aec6bfb87` |

两集合互斥：由 `pqa_labeled` 全量 1,000 条按固定种子（42）打散切半得到。
实验时用 `benchmark.limit` 控制取多少（例如 `limit: 6` → dev 3 / test 3 做冒烟；
`limit: 400` → dev 200 / test 200 做正式对比）。

## 行格式

```json
{
  "id": "21164063",
  "question": "Is there a role for fondaparinux in perioperative bridging?",
  "contexts": [{"id": 1, "text": "一个摘要段落"}, {"id": 2, "text": "..."}],
  "final_decision": "yes | no | maybe",
  "long_answer": "专家的长篇解释（可选）"
}
```

- `contexts[].id` 就是任务里要求引用的摘要编号（`Evidence: 1, 3` 里的数字）。
- 评分器只认 `Answer:` 行的三分类与 `Evidence:` 行的编号存在性。

## 重新生成

数据来自 [qiaojin/PubMedQA](https://huggingface.co/datasets/qiaojin/PubMedQA) 的
`pqa_labeled` 标注集。重新生成（需要能访问 Hugging Face；国内可用镜像）：

```bash
# 方式一：直接下载（走 HF 镜像）
HF_ENDPOINT=https://hf-mirror.com python scripts/fetch_med_ebm_data.py

# 方式二：已有 pqa_labeled 的 parquet，离线转换
python scripts/fetch_med_ebm_data.py --parquet /path/to/train-00000-of-00001.parquet
```

脚本会写出 `dev.jsonl` 与 `test.jsonl`（各 500 条，固定种子、互斥）。

## 许可与引用

- 数据派生自 **PubMedQA**（Jin et al., 2019）。PubMed 摘要的版权归 NLM 与原作者；
  再分发请遵循 PubMedQA 与 PubMed 的使用条款，商业用途请自行确认许可。
- 引用：

```bibtex
@inproceedings{jin2019pubmedqa,
  title     = {PubMedQA: A Dataset for Biomedical Research Question Answering},
  author    = {Jin, Qiao and Dhingra, Bhuwan and Liu, Zhengping and Cohen, William and Lu, Xinghua},
  booktitle = {EMNLP-IJCNLP},
  year      = {2019}
}
```
