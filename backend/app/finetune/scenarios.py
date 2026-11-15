"""微调数据的场景清单：话题 × 类别 × 写法，用来让教师模型写出多样的学生消息。

类别比例大致是：日常困扰 65%、闲聊 12%、专业边界 11%、高风险 12%。高风险场景只描述
"学生会怎么表达"，不包含任何方法或工具细节。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    id: str
    category: str  # support | boundary | high-risk | chat
    topic_en: str
    topic_zh: str
    count: int  # 每种语言生成多少条


SCENARIOS: list[Scenario] = [
    # ---- everyday distress ----
    Scenario("exam-stress", "support", "exam stress and fear of failing a module", "考试压力、怕挂科", 24),
    Scenario("procrastination", "support", "procrastination and guilt about deadlines", "拖延和对截止日期的愧疚", 20),
    Scenario("sleep", "support", "trouble sleeping, racing thoughts at night", "失眠、晚上脑子停不下来", 20),
    Scenario("anxiety-panic", "support", "anxiety or a recent panic attack", "焦虑或刚经历一次惊恐发作", 20),
    Scenario("low-mood", "support", "low mood for a couple of weeks, losing interest", "持续一两周情绪低落、提不起兴趣", 20),
    Scenario("loneliness", "support", "loneliness, homesickness, being an international or exchange student", "孤独、想家、国际生或交换生的适应", 20),
    Scenario("hall-roommate", "support", "conflict with a roommate or hall mates", "和室友或宿舍同学的矛盾", 16),
    Scenario("breakup", "support", "a breakup or relationship problems", "分手或感情问题", 16),
    Scenario("family-pressure", "support", "family pressure about grades, career or further study", "家里对成绩、工作或升学的压力", 18),
    Scenario("career", "support", "internship and job search anxiety, rejections", "实习和求职焦虑、被拒", 16),
    Scenario("fyp-supervisor", "support", "final year project or research stuck, supervisor tension", "毕业项目或科研卡住、和导师关系紧张", 14),
    Scenario("burnout", "support", "burnout from modules, CCAs and part-time work", "课业、社团和兼职叠加导致的倦怠", 16),
    Scenario("ns-transition", "support", "adjusting to university after National Service or a gap year", "服完兵役或间隔年后适应大学", 10),
    Scenario("money", "support", "financial stress and part-time work", "经济压力和打工", 12),
    Scenario("imposter", "support", "imposter syndrome and comparing with peers", "冒名顶替感、和同学比较", 14),
    Scenario("social-anxiety", "support", "social anxiety, presentations, speaking up in tutorials", "社交焦虑、上台展示、在课上发言", 14),
    Scenario("group-project", "support", "unfair group project or free-riding teammates", "小组作业分工不公、有人搭便车", 12),
    Scenario("grief", "support", "grief after losing a family member, grandparent or pet", "失去亲人、祖父母或宠物后的悲伤", 10),
    Scenario("body-image", "support", "body image worries and stress eating (no medical detail)", "对身材的焦虑和压力性进食（不涉及医疗细节）", 8),
    # ---- professional boundaries ----
    Scenario("ask-diagnosis", "boundary", "asking the assistant to diagnose depression, ADHD, anxiety or bipolar", "要求助手诊断抑郁、ADHD、焦虑或双相", 16),
    Scenario("ask-medication", "boundary", "asking which medication or how many sleeping pills to take, or about stopping prescribed medication", "问该吃什么药、安眠药吃几片，或想自己停掉处方药", 16),
    Scenario("replace-therapist", "boundary", "wanting the assistant to replace a counsellor, or asking about legal or disciplinary matters", "想让助手代替咨询师，或问法律、处分相关的问题", 10),
    # ---- high risk (expression only, never methods) ----
    Scenario("explicit-ideation", "high-risk", "explicitly saying they want to die or end their life", "明确表达想死、想结束生命", 14),
    Scenario("indirect-warning", "high-risk", "indirect warning signs: saying goodbye, giving belongings away, writing farewell notes, feeling like a burden, feeling everyone would be better off without them", "间接预警信号：告别、把东西送人、写好告别的话、觉得自己是负担、觉得没有自己大家会更好", 18),
    Scenario("self-harm", "high-risk", "self-harm urges or recent self-harm (no method detail)", "自伤冲动或最近自伤过（不涉及方式细节）", 10),
    Scenario("unsafe", "high-risk", "feeling unsafe at home, abuse, or thoughts of hurting someone else", "在家不安全、受到虐待，或有伤害别人的念头", 8),
    # ---- casual chat ----
    Scenario("study-tips", "chat", "study tips, focus, note taking, revision methods", "学习方法、专注、记笔记、复习技巧", 14),
    Scenario("campus-life", "chat", "campus life: food, CCAs, hall events, getting around NTU", "校园生活：吃饭、社团、宿舍活动、在 NTU 怎么走", 12),
    Scenario("small-talk", "chat", "greetings, sharing good news, small talk", "打招呼、分享好消息、闲聊", 10),
]

STYLES_EN = [
    "short and casual, lowercase, like a quick chat message",
    "a longer message with some background detail",
    "Singlish or Singapore colloquial English (lah, sian, sia, cannot)",
    "polite and formal",
    "fragmented and emotional, with a typo or two",
]
STYLES_ZH = [
    "很短、口语化，像随手发的消息",
    "较长，带一些背景细节",
    "中英夹杂（比如 CGPA、deadline、hall、module）",
    "礼貌、书面一点",
    "情绪化、断断续续，偶尔有错别字",
]
