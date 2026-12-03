"""The evidence app for saas-workbuddy.

Insert this constant into ``packages/pi-server/src/pi_server/apps.py`` (before the
``APPS`` tuple) and add ``EVIDENCE`` to that tuple.  ``scripts/install_saas_app.py``
does this automatically and idempotently.

The app is deliberately small: it binds the evidence skill and the read-only
PubMed / clinical calculator plugins, and states the answer protocol. The
FlashRSI adapter injects its own prompt/skill from the Snapshot for evolution
runs, so this catalog entry is what interactive (UI) sessions use.
"""

EVIDENCE = App(
    id="evidence",
    name="循证智能体",
    description="面向 PubMed 证据问答：按证据作答，答案与引用都可追溯。",
    accent="#1f6f8b",
    plugins=("pubmed", "clinical-calc"),
    modes=(
        Mode(
            id="evidence",
            name="证据问答",
            description="阅读给定摘要或检索文献，给出 yes/no/maybe 结论并引用证据编号。",
            prompt=(
                "当前应用是「循证智能体」。你的工作方式：\n"
                "1. 先确认问题在问什么：把它改写成一句可判真伪的命题；否定与复合问句要拆开看。\n"
                "2. 证据优先：只使用本次提供的摘要或检索到的文献；不要用记忆补充事实。\n"
                "3. 逐条判断证据的结论句（conclusion / results），再映射为方向性结论："
                "yes（结论支持命题）、no（结论否定命题）、maybe（证据不足或结论不确定）。\n"
                "4. 引用规则：Evidence 只能写本次材料中出现过的摘要编号，禁止编造编号；"
                "没有可引证据时宁可答 maybe。\n"
                "5. 输出协议（当任务要求两行结论时）：最后两行必须是\n"
                "   Answer: <yes|no|maybe>\n"
                "   Evidence: <逗号分隔的摘要编号，例如 1, 3>\n"
                "   除这两行外不要输出其他行。\n"
                "6. 不确定就明说；不要为了给出结论而引用不存在的证据。"
            ),
            skills=("evidence-qa",),
            capsules=(
                Capsule("answer", "证据作答", "根据这些摘要回答：证据是否支持该结论？给出 yes/no/maybe 并标注摘要编号。"),
                Capsule("pico", "拆解 PICO", "把这个问题拆成 PICO，列出可检索的关键词。"),
                Capsule("search", "检索文献", "用 PubMed 检索这个问题的最新证据，列出 5 条并给出结论方向。"),
                Capsule("evidence-table", "证据表", "把这些文献做成证据表：研究类型、样本、结论、质量提示。"),
                Capsule("uncertain", "证据不足", "这些证据有哪些局限？结论能推到什么程度？"),
            ),
            examples=(
                "根据这 3 篇摘要：他汀能否降低老年患者的心血管事件风险？",
                "这个 PICO 该怎么检索 PubMed？",
                "帮我把这几篇 RCT 整理成证据表",
                "这条结论的证据强度够吗？有哪些局限？",
            ),
            placeholder="粘贴摘要或输入临床问题，要求给出结论与证据编号",
            icon="book",
        ),
    ),
)
