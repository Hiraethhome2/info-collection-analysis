"""
Markdown 报告生成模块
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Markdown 报告生成器"""

    @staticmethod
    def generate(topic: str, posts: List[Dict], analysis: Dict,
                 analysis_level: str, config: Optional[Dict] = None) -> str:
        """
        生成完整 Markdown 分析报告
        """
        lines = []
        now = datetime.now().strftime("%Y-%m-%d %H:%M")

        # ====== 头部 ======
        lines.append(f"# 🔍 小红书分析报告: {topic}")
        lines.append("")
        lines.append(f"- **分析时间**: {now}")
        lines.append(f"- **分析深度**: {analysis_level}")
        lines.append(f"- **搜索主题**: {topic}")
        lines.append("")

        # ====== 摘要 ======
        stats = analysis.get("stats", {})
        total = stats.get("total", 0)
        if total > 0:
            lines.append("## 📊 数据概览")
            lines.append("")
            lines.append(f"| 指标 | 数值 |")
            lines.append(f"|------|------|")
            lines.append(f"| 采集帖子数 | {total} |")
            lines.append(f"| 含视频帖 | {stats.get('with_video', 0)} |")
            lines.append(f"| 含图片帖 | {stats.get('with_images', 0)} |")
            lines.append(f"| 总点赞 | {ReportGenerator._fmt_count(stats.get('total_likes', 0))} |")
            lines.append(f"| 总收藏 | {ReportGenerator._fmt_count(stats.get('total_collects', 0))} |")
            lines.append(f"| 总评论 | {ReportGenerator._fmt_count(stats.get('total_comments', 0))} |")
            lines.append(f"| 平均点赞/帖 | {ReportGenerator._fmt_count(stats.get('avg_likes', 0))} |")
            lines.append(f"| 平均收藏/帖 | {ReportGenerator._fmt_count(stats.get('avg_collects', 0))} |")
            lines.append(f"| 平均评论/帖 | {ReportGenerator._fmt_count(stats.get('avg_comments', 0))} |")
            lines.append("")

        # ====== 关键词 ======
        keywords = analysis.get("keywords", [])
        if keywords:
            lines.append("## 🏷️ 高频关键词 Top 20")
            lines.append("")
            for i, kw in enumerate(keywords[:20], 1):
                bar = "▍" * (kw["count"] // 2)
                lines.append(f"  {i:2d}. **{kw['word']}** ({kw['count']}次) {bar}")
            lines.append("")

        # ====== 话题标签 ======
        topics = analysis.get("topics", [])
        if topics:
            lines.append("## 🏷️ 话题标签")
            lines.append("")
            for t in topics[:10]:
                lines.append(f"- **#{t['tag']}** — {t['count']}个帖子提及")
            lines.append("")

        # ====== 热门帖子 ======
        top_posts = analysis.get("top_posts", [])
        if top_posts:
            lines.append("## 🔥 热门帖子 Top 10")
            lines.append("")
            for i, p in enumerate(top_posts[:10], 1):
                likes_fmt = ReportGenerator._fmt_count(p.get("likes", 0))
                collects_fmt = ReportGenerator._fmt_count(p.get("collects", 0))
                lines.append(f"  {i}. **{p['title']}** — by {p.get('author', '?')}")
                lines.append(f"     👍 {likes_fmt}  ⭐ {collects_fmt}  🔗 [{p.get('url','')[:50]}...]({p.get('url','')})")
            lines.append("")

        # ====== 情感分析 ======
        if "sentiment" in analysis:
            sentiment = analysis["sentiment"]
            dist = sentiment.get("distribution", {})
            lines.append("## 😊 情感分析")
            lines.append("")
            lines.append(f"| 情感 | 占比 |")
            lines.append(f"|------|------|")
            for label, val in dist.items():
                emoji = {"positive": "🟢", "neutral": "🟡", "negative": "🔴"}.get(label, "⚪")
                lines.append(f"| {emoji} {label.capitalize()} | {val} |")
            lines.append("")
            # 特别正/负的帖子
            details = sentiment.get("details", [])
            pos_posts = [d for d in details if d.get("sentiment") == "positive"][:3]
            neg_posts = [d for d in details if d.get("sentiment") == "negative"][:3]
            if pos_posts:
                lines.append("### 🟢 正面典型")
                for p in pos_posts:
                    lines.append(f"- [{p['title']}]({p.get('url','')})")
            if neg_posts:
                lines.append("### 🔴 负面典型")
                for p in neg_posts:
                    lines.append(f"- [{p['title']}]({p.get('url','')})")
            lines.append("")

        # ====== 观点摘录 ======
        if "viewpoints" in analysis:
            viewpoints = analysis["viewpoints"]
            if viewpoints:
                lines.append("## 💡 代表性观点")
                lines.append("")
                for v in viewpoints[:10]:
                    lines.append(f"  > {v['text']}")
                    lines.append(f"> — 来自 *{v.get('source', '')}* (👍{ReportGenerator._fmt_count(v.get('likes',0))})")
                lines.append("")

        # ====== LLM 总结 (deep) ======
        # ====== 分片对比 ======
        stratified = analysis.get("stratified", {})
        if stratified.get("available"):
            groups = stratified.get("groups", {})
            lines.append("## 📊 分片对比：综合 vs 最热 vs 最新")
            lines.append("")
            lines.append(f"| 指标 | {' | '.join(groups.keys())} |")
            lines.append(f"|------|{'|'.join('---' for _ in groups)}|")
            lines.append(f"| 帖子数 | {' | '.join(str(g['count']) for g in groups.values())} |")
            lines.append(f"| 平均点赞 | {' | '.join(str(g['avg_likes']) for g in groups.values())} |")
            lines.append(f"| 平均收藏 | {' | '.join(str(g['avg_collects']) for g in groups.values())} |")
            lines.append(f"| 平均评论 | {' | '.join(str(g['avg_comments']) for g in groups.values())} |")
            lines.append(f"| 视频占比 | {' | '.join(g['video_ratio'] for g in groups.values())} |")
            lines.append(f"| 图片占比 | {' | '.join(g['image_ratio'] for g in groups.values())} |")
            lines.append("")

            # 各来源的热门标签
            for src, g in groups.items():
                tags = g.get("top_tags", [])
                if tags:
                    lines.append(f"### {src} 热门标签")
                    for t in tags[:5]:
                        lines.append(f"- #{t['tag']} ({t['count']})次")
                    lines.append("")

            # 差异洞察
            insight = stratified.get("insight", "")
            if insight:
                lines.append(f"> 💡 **洞察**: {insight}")
                lines.append("")

        if "llm_summary" in analysis:
            summary = analysis["llm_summary"]
            lines.append("## 🤖 深度分析（LLM 综合总结）")
            lines.append("")
            lines.append(summary)
            lines.append("")

        # ====== 主题分析 (deep) ======
        if "themes" in analysis:
            themes = analysis["themes"]
            if themes:
                lines.append("## 🧩 核心主题")
                lines.append("")
                for t in themes:
                    name = t.get("theme", "?")
                    count = t.get("count", 0)
                    desc = t.get("description", "")
                    lines.append(f"### {name} ({count}篇)")
                    lines.append("")
                    lines.append(f"{desc}")
                    lines.append("")

        # ====== 完整帖子列表 ======
        lines.append("## 📋 完整帖子列表")
        lines.append("")
        for i, p in enumerate(posts, 1):
            lines.append(f"### {i}. {p.get('title', '无标题')}")
            if p.get("author"):
                lines.append(f"- 👤 {p['author']}")
            lines.append(f"- 🔗 [查看原帖]({p.get('url', '')})")
            if p.get("likes"):
                likes_fmt = ReportGenerator._fmt_count(p.get("likes", 0))
                lines.append(f"- 👍 {likes_fmt}")
            if p.get("text"):
                text = p["text"][:500]
                lines.append(f"- 📝 {text}")
            lines.append("")

        return "\n".join(lines)

    @staticmethod
    def _fmt_count(n: int) -> str:
        """格式化数字，兼容字符串输入"""
        if isinstance(n, str):
            try:
                n = int(n.replace(",", ""))
            except (ValueError, TypeError):
                return str(n)
        if isinstance(n, (int, float)):
            if n >= 10000:
                return f"{n/10000:.1f}万"
            return str(int(n))
        return str(n)
