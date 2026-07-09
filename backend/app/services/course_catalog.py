"""Built-in course catalog and filename-based course recognition.

The first stage intentionally keeps recognition deterministic: it uses existing
course names plus a broad Chinese university course catalog and matches them
against the uploaded filename. Later stages can replace this service with OCR,
document parsing, embeddings, or LLM classification while keeping the API shape.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class CourseMatch:
    """A recognized course name with a simple confidence label."""

    name: str
    confidence: str
    matched_text: str


# Common Chinese undergraduate course names collected from public curriculum and
# major-introduction pages. This is not a national canonical registry; it is a
# practical seed list for first-stage automatic filing.
BUILTIN_COURSE_NAMES: tuple[str, ...] = (
    "思想道德与法治",
    "中国近现代史纲要",
    "马克思主义基本原理",
    "毛泽东思想和中国特色社会主义理论体系概论",
    "习近平新时代中国特色社会主义思想概论",
    "形势与政策",
    "军事理论",
    "大学英语",
    "英语听说",
    "大学语文",
    "体育",
    "职业生涯规划",
    "创新创业基础",
    "劳动教育",
    "高等数学",
    "线性代数",
    "概率论与数理统计",
    "复变函数",
    "积分变换",
    "离散数学",
    "数值分析",
    "数学建模",
    "大学物理",
    "大学物理实验",
    "普通化学",
    "无机化学",
    "有机化学",
    "分析化学",
    "物理化学",
    "生物化学",
    "工程制图",
    "工程训练",
    "工程力学",
    "理论力学",
    "材料力学",
    "流体力学",
    "结构力学",
    "机械原理",
    "机械设计",
    "机械制造基础",
    "机械工程材料",
    "互换性与技术测量",
    "液压与气压传动",
    "电工电子技术",
    "电路",
    "电路分析",
    "模拟电子技术",
    "数字电子技术",
    "电子技术基础",
    "电磁场与电磁波",
    "信号与系统",
    "数字信号处理",
    "通信原理",
    "通信电子线路",
    "微机原理与接口技术",
    "单片机原理及应用",
    "嵌入式系统",
    "电机学",
    "电力电子技术",
    "电力系统分析",
    "电力系统继电保护",
    "高电压技术",
    "发电厂电气部分",
    "自动控制原理",
    "现代控制理论",
    "过程控制",
    "运动控制系统",
    "传感器与检测技术",
    "自动检测技术",
    "PLC原理及应用",
    "控制系统仿真",
    "机器人学",
    "数据结构",
    "算法设计与分析",
    "程序设计基础",
    "C语言程序设计",
    "面向对象程序设计",
    "Java程序设计",
    "Python程序设计",
    "数据库原理",
    "数据库系统原理",
    "操作系统",
    "计算机组成原理",
    "计算机网络",
    "编译原理",
    "软件工程",
    "软件项目管理",
    "Web前端开发",
    "移动应用开发",
    "人工智能",
    "机器学习",
    "深度学习",
    "数据挖掘",
    "大数据技术原理与应用",
    "计算机视觉",
    "自然语言处理",
    "信息安全",
    "密码学",
    "网络安全",
    "云计算",
    "物联网技术",
    "土木工程材料",
    "土力学",
    "基础工程",
    "混凝土结构设计原理",
    "钢结构设计原理",
    "房屋建筑学",
    "工程测量",
    "工程地质",
    "桥梁工程",
    "道路勘测设计",
    "水力学",
    "水文学原理",
    "水利工程施工",
    "水工建筑物",
    "环境工程原理",
    "环境监测",
    "环境影响评价",
    "材料科学基础",
    "材料成形原理",
    "金属材料学",
    "高分子化学",
    "高分子物理",
    "化工原理",
    "化学反应工程",
    "过程装备设计",
    "微观经济学",
    "宏观经济学",
    "政治经济学",
    "计量经济学",
    "财政学",
    "金融学",
    "国际金融",
    "国际贸易",
    "会计学",
    "财务管理",
    "管理学",
    "市场营销",
    "组织行为学",
    "人力资源管理",
    "运营管理",
    "管理信息系统",
    "统计学",
    "审计学",
    "经济法",
    "民法",
    "刑法",
    "行政法与行政诉讼法",
    "商法",
    "国际法",
    "知识产权法",
    "法理学",
    "宪法学",
    "新闻学概论",
    "传播学概论",
    "广告学概论",
    "中国文学史",
    "外国文学史",
    "现代汉语",
    "古代汉语",
    "语言学概论",
    "教育学",
    "心理学",
    "教育心理学",
    "社会学概论",
    "社会调查方法",
    "人体解剖学",
    "生理学",
    "病理学",
    "药理学",
    "诊断学",
    "内科学",
    "外科学",
    "护理学基础",
    "临床医学概论",
    "遗传学",
    "细胞生物学",
    "分子生物学",
    "微生物学",
    "生态学",
    "植物学",
    "动物学",
    "建筑设计基础",
    "建筑构造",
    "建筑物理",
    "城市规划原理",
    "设计基础",
    "平面构成",
    "色彩构成",
    "立体构成",
    "中外美术史",
    "设计史",
)

COURSE_ALIASES: dict[str, tuple[str, ...]] = {
    "大学英语": ("大英", "综合英语"),
    "高等数学": ("高数", "微积分"),
    "线性代数": ("线代",),
    "概率论与数理统计": ("概率统计", "概率论", "数理统计"),
    "大学物理": ("大物",),
    "大学物理实验": ("大物实验",),
    "模拟电子技术": ("模电", "模拟电路"),
    "数字电子技术": ("数电", "数字电路"),
    "自动控制原理": ("自控", "自控原理", "控制原理"),
    "电力电子技术": ("电力电子",),
    "微机原理与接口技术": ("微机原理", "微机接口"),
    "单片机原理及应用": ("单片机",),
    "PLC原理及应用": ("PLC",),
    "数据结构": ("数据结构与算法",),
    "算法设计与分析": ("算法分析", "算法"),
    "数据库系统原理": ("数据库", "数据库原理"),
    "计算机组成原理": ("计组", "组成原理"),
    "计算机网络": ("计网",),
    "操作系统": ("OS",),
    "编译原理": ("编译",),
    "机器学习": ("ML",),
    "深度学习": ("DL",),
    "自然语言处理": ("NLP",),
    "计算机视觉": ("CV",),
    "管理信息系统": ("MIS",),
    "人力资源管理": ("人资",),
}

FILENAME_NOISE_WORDS = (
    "课件",
    "课堂",
    "笔记",
    "作业",
    "答案",
    "试卷",
    "真题",
    "复习",
    "资料",
    "讲义",
    "实验",
    "期中",
    "期末",
    "考试",
    "第",
    "章",
    "周",
    "lecture",
    "slides",
    "homework",
    "assignment",
    "exam",
    "midterm",
    "final",
    "note",
    "notes",
)


def normalize_course_text(value: str) -> str:
    """Normalize Chinese/English course text for forgiving comparisons."""

    normalized = value.lower()
    normalized = re.sub(r"\s+", "", normalized)
    normalized = re.sub(r"[()（）【】\[\]{}《》<>「」『』·•,，.。:：;；_+\-—/\\|]+", "", normalized)
    return normalized


def searchable_filename(filename: str) -> str:
    """Strip extension and common material words from a filename."""

    stem = Path(filename or "").stem
    searchable = normalize_course_text(stem)
    for word in FILENAME_NOISE_WORDS:
        searchable = searchable.replace(normalize_course_text(word), "")
    return searchable


def iter_course_terms(course_names: Iterable[str]) -> Iterable[tuple[str, str]]:
    """Yield course names and aliases as canonical-name/search-term pairs."""

    for name in course_names:
        yield name, name
        for alias in COURSE_ALIASES.get(name, ()):
            yield name, alias


def match_course_name(filename: str, existing_course_names: Iterable[str] = ()) -> CourseMatch | None:
    """Find the most likely course for an uploaded filename.

    Existing course names get matched first so user-created courses win over the
    built-in catalog. If several names match, the longest normalized term wins.
    """

    target = searchable_filename(filename)
    if not target:
        return None

    candidates: list[tuple[int, int, str, str, str]] = []
    search_groups = ((1, tuple(existing_course_names)), (0, BUILTIN_COURSE_NAMES))

    for source_priority, names in search_groups:
        for canonical_name, term in iter_course_terms(names):
            normalized_term = normalize_course_text(term)
            if len(normalized_term) < 2:
                continue
            if normalized_term in target:
                exact_bonus = 50 if target == normalized_term else 0
                candidates.append(
                    (
                        source_priority,
                        len(normalized_term) + exact_bonus,
                        canonical_name,
                        "high" if len(normalized_term) >= 4 or exact_bonus else "medium",
                        term,
                    )
                )

    if not candidates:
        return None

    candidates.sort(reverse=True)
    _, _, name, confidence, matched_text = candidates[0]
    return CourseMatch(name=name, confidence=confidence, matched_text=matched_text)
