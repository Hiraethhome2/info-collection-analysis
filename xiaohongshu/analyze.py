"""
内容分析模块 - 三级深度

basic:       词频统计 + 点赞排序 + 话题提炼
intermediate: 情感分析 + 观点聚类 + 关键词提取
deep:        LLM 长文总结 + 跨贴主题聚合
"""

import json
import logging
import httpx
import os
import re
from collections import Counter
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class Analyzer:
    """帖子内容分析器"""

    def __init__(self, level: str = "intermediate",
                 llm_api_key: str = "",
                 llm_model: str = "deepseek-v4-flash",
                 llm_base_url: str = "https://api.deepseek.com"):
        self.level = level
        self.llm_api_key = llm_api_key or os.environ.get("DEEPSEEK_API_KEY", "")
        self.llm_model = llm_model
        self.llm_base_url = llm_base_url

    def analyze(self, posts: List[Dict]) -> Dict:
        """
        对帖子列表执行全部分析
        返回结构化分析结果
        """
        result = {
            "stats": self._basic_stats(posts),
        }

        # 基础分析（始终执行）
        result["keywords"] = self._extract_keywords(posts)
        result["top_posts"] = self._rank_posts(posts)
        result["topics"] = self._extract_topics(posts)

        # 分片对比（如果有来源标签）
        result["stratified"] = self._compare_sorts(posts)

        # 中级分析
        if self.level in ("intermediate", "deep"):
            result["sentiment"] = self._sentiment_analysis(posts)
            result["viewpoints"] = self._cluster_viewpoints(posts)

        # 深度分析（需要 LLM）
        if self.level == "deep":
            if self.llm_api_key:
                result["llm_summary"] = self._llm_summary(posts)
                result["themes"] = self._llm_theme_analysis(posts)
            else:
                logger.warning("⚠️ deep 模式需要设置 LLM API Key")
                result["llm_summary"] = "（未提供 LLM API Key，跳过深度分析）"
                result["themes"] = []

        return result

    # ---------- 基础统计 ----------

    def _basic_stats(self, posts: List[Dict]) -> Dict:
        """帖子基础统计"""
        total = len(posts)
        if total == 0:
            return {"total": 0}

        with_video = sum(1 for p in posts if p.get("video"))
        with_images = sum(1 for p in posts if p.get("images"))
        total_likes = sum(self._parse_count(p.get("likes", "0")) for p in posts)
        total_collects = sum(self._parse_count(p.get("collects", "0")) for p in posts)
        total_comments = sum(self._parse_count(p.get("comments", "0")) for p in posts)

        return {
            "total": total,
            "with_video": with_video,
            "with_images": with_images,
            "total_likes": total_likes,
            "total_collects": total_collects,
            "total_comments": total_comments,
            "avg_likes": round(total_likes / total, 1),
            "avg_collects": round(total_collects / total, 1),
            "avg_comments": round(total_comments / total, 1),
        }

    # ---------- 关键词提取 (basic) ----------

    def _extract_keywords(self, posts: List[Dict]) -> List[Dict]:
        """提取并排序高频关键词"""
        all_text = " ".join(
            f"{p.get('title', '')} {p.get('text', '')}"
            for p in posts
        )

        # 中文分词（简单词频）
        # 用正则匹配中文字词（2-6 字短语）
        # 清理话题标签残留
        # 清理话题标签残留（小红书正文中的 [话题] 后缀）
        all_text = all_text.replace('话题', '')
        words = re.findall(r'[\u4e00-\u9fff]{2,6}', all_text)

        # 过滤停用词
        stop_words = {
            "这个", "那个", "什么", "怎么", "可以", "就是", "因为", "所以",
            "但是", "没有", "不是", "一个", "我们", "他们", "自己", "知道",
            "如果", "觉得", "之后", "之前", "还是", "已经", "可能", "这样",
            "时候", "开始", "继续", "还有", "所有", "大家", "真的", "非常",
            "话题", "向右", "仅供参考",
        }
        words = [w for w in words if w not in stop_words and len(w) >= 2]

        counter = Counter(words)
        return [{"word": w, "count": c} for w, c in counter.most_common(30)]

    # ---------- 帖子排序 (basic) ----------

    def _rank_posts(self, posts: List[Dict]) -> List[Dict]:
        """按热度排序帖子"""
        scored = []
        for p in posts:
            likes = self._parse_count(p.get("likes", "0"))
            score = likes * 1.0
            scored.append({
                "title": p.get("title", ""),
                "url": p.get("url", ""),
                "author": p.get("author", ""),
                "likes": likes,
                "collects": self._parse_count(p.get("collects", "0")),
                "comments": self._parse_count(p.get("comments", "0")),
                "score": score,
            })

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:15]

    # ---------- 话题/标签提取 (basic) ----------

    def _extract_topics(self, posts: List[Dict]) -> List[Dict]:
        """提取帖子中出现的话题标签"""
        all_tags = Counter()
        for p in posts:
            for tag in p.get("tags", []):
                if tag:
                    all_tags[tag] += 1
        return [{"tag": t, "count": c} for t, c in all_tags.most_common(20)]

    # ---------- 情感分析 (intermediate) ----------

    def _sentiment_analysis(self, posts: List[Dict]) -> Dict:
        """
        简单情感分析（基于关键词词典）
        更精确的情感分析可以用 transformers/vader，但依赖太重
        """
        positive_words = {
            "好", "棒", "赞", "喜欢", "推荐", "值得", "不错", "优秀", "惊喜",
            "满意", "开心", "开心", "强烈", "必看", "绝了", "太棒了",
        }
        negative_words = {
            "差", "烂", "糟", "失望", "后悔", "不行", "垃圾", "失败",
            "糟糕", "踩雷", "避雷", "不要", "别买", "不值得", "亏了",
        }

        results = []
        for p in posts:
            text = f"{p.get('title', '')} {p.get('text', '')}"
            text_lower = text.lower()

            pos_count = sum(1 for w in positive_words if w in text_lower)
            neg_count = sum(1 for w in negative_words if w in text_lower)
            total = pos_count + neg_count
            sentiment = "neutral"
            score = 0.0
            if total > 0:
                score = (pos_count - neg_count) / total
                if score > 0.3:
                    sentiment = "positive"
                elif score < -0.3:
                    sentiment = "negative"

            results.append({
                "title": p.get("title", ""),
                "url": p.get("url", ""),
                "sentiment": sentiment,
                "score": round(score, 2),
                "pos_count": pos_count,
                "neg_count": neg_count,
            })

        # 汇总
        total = len(results)
        if total == 0:
            return {"distribution": {}, "details": []}

        pos = sum(1 for r in results if r["sentiment"] == "positive")
        neg = sum(1 for r in results if r["sentiment"] == "negative")
        neu = sum(1 for r in results if r["sentiment"] == "neutral")

        return {
            "distribution": {
                "positive": f"{pos} ({pos/total*100:.0f}%)",
                "neutral": f"{neu} ({neu/total*100:.0f}%)",
                "negative": f"{neg} ({neg/total*100:.0f}%)",
            },
            "details": results,
        }

    # ---------- 观点聚类 (intermediate) ----------

    def _cluster_viewpoints(self, posts: List[Dict]) -> List[Dict]:
        """
        提取代表性观点片段
        按互动量排序提取关键句
        """
        viewpoints = []
        for p in posts:
            text = p.get("text", "")
            if not text or len(text) < 10:
                continue

            # 按句号分句
            sentences = re.split(r'[。！？.!?]', text)
            for s in sentences:
                s = s.strip()
                if 10 <= len(s) <= 200:
                    likes = self._parse_count(p.get("likes", "0"))
                    viewpoints.append({
                        "text": s,
                        "source": p.get("title", ""),
                        "author": p.get("author", ""),
                        "likes": likes,
                    })

        # 按热度排序，去重
        seen = set()
        unique = []
        for v in sorted(viewpoints, key=lambda x: x["likes"], reverse=True):
            norm = v["text"][:30]
            if norm not in seen:
                seen.add(norm)
                unique.append(v)

        return unique[:20]

    # ---------- 分片对比 ----------

    def _compare_sorts(self, posts: List[Dict]) -> Dict:
        """按来源（综合/最热/最新）对比分析"""
        from collections import defaultdict

        groups = defaultdict(list)
        for p in posts:
            src = p.get("sort_source", "unknown")
            groups[src].append(p)

        if len(groups) <= 1:
            return {"available": False, "message": "单一来源，无需对比"}

        comparison = {"available": True, "groups": {}}
        for src, group in groups.items():
            n = len(group)
            total_likes = sum(self._parse_count(p.get("likes", "0")) for p in group)
            total_collects = sum(self._parse_count(p.get("collects", "0")) for p in group)
            total_comments = sum(self._parse_count(p.get("comments", "0")) for p in group)
            with_video = sum(1 for p in group if p.get("video"))
            with_images = sum(1 for p in group if p.get("images", []))

            # 该来源的热门话题
            tags = Counter()
            for p in group:
                for t in p.get("tags", []):
                    if t:
                        tags[t] += 1

            comparison["groups"][src] = {
                "count": n,
                "avg_likes": round(total_likes / n, 1) if n else 0,
                "avg_collects": round(total_collects / n, 1) if n else 0,
                "avg_comments": round(total_comments / n, 1) if n else 0,
                "video_ratio": f"{with_video}/{n} ({with_video/n*100:.0f}%)" if n else "0",
                "image_ratio": f"{with_images}/{n} ({with_images/n*100:.0f}%)" if n else "0",
                "top_tags": [{"tag": t, "count": c}
                             for t, c in tags.most_common(10)],
            }

        # 差异摘要
        srcs = list(groups.keys())
        if len(srcs) >= 2:
            a, b = srcs[0], srcs[1]
            avg_a = comparison["groups"][a]["avg_likes"]
            avg_b = comparison["groups"][b]["avg_likes"]
            if avg_a > avg_b * 1.5:
                comparison["insight"] = f"{a} 的平均互动({avg_a})显著高于 {b}({avg_b})，说明该来源的帖子热度更高"
            elif avg_b > avg_a * 1.5:
                comparison["insight"] = f"{b} 的平均互动({avg_b})显著高于 {a}({avg_a})，说明该来源的帖子热度更高"
            else:
                comparison["insight"] = f"{a} 和 {b} 的综合互动水平接近"

        return comparison

    # ---------- LLM 分析 (deep) ----------

    def _llm_call(self, prompt: str, max_tokens: int = 2000, temperature: float = 0.3) -> Optional[str]:
        """用 httpx 直调 DeepSeek API（绕过 openai SDK 兼容性问题）"""
        try:
            import httpx
            payload = {
                "model": self.llm_model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.llm_api_key}",
            }
            resp = httpx.post(
                f"{self.llm_base_url}/chat/completions",
                json=payload,
                headers=headers,
                timeout=60,
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("choices"):
                return data["choices"][0].get("message", {}).get("content", "")
            return None
        except Exception as e:
            logger.error(f"❌ LLM 调用失败: {e}")
            return None

    def _llm_summary(self, posts: List[Dict]) -> str:
        """用 LLM 生成综合总结"""
        post_summaries = []
        for p in posts[:30]:
            post_summaries.append(
                f"标题: {p.get('title', '')}\n"
                f"正文: {p.get('text', '')[:500]}\n"
                f"互动: 👍{p.get('likes','')} ⭐{p.get('collects','')} 💬{p.get('comments','')}\n"
            )

        prompt = (
            "以下是小红书上关于同一主题的帖子集合。请分析：\n\n"
            "1. **主要观点和态度**：不同帖子有哪些核心观点？整体情绪是正面/负面/中立？\n"
            "2. **共识与分歧**：哪些观点被多数人认同？哪些存在争议？\n"
            "3. **独特发现**：有什么出乎意料的见解或角度？\n"
            "4. **关键建议**：对关注这个主题的人有什么实用建议？\n\n"
            "帖子列表：\n\n" + "\n---\n".join(post_summaries) +
            "\n\n请用中文回答，结构清晰。"
        )

        content = self._llm_call(prompt, max_tokens=2000, temperature=0.3)
        if content is not None:
            return content
        return "（LLM 分析出错）"

    def _llm_theme_analysis(self, posts: List[Dict]) -> List[Dict]:
        """用 LLM 提取深层主题"""
        titles_text = "\n".join(
            f"- 《{p.get('title', '')}》"
            for p in posts[:20]
        )

        prompt = (
            f"以下是小红的帖子标题列表，请找出 3-5 个核心主题（theme），"
            f"每个主题给出：主题名称、涉及帖子数、一句话描述。\n\n"
            f"{titles_text}\n\n"
            f"请用 JSON 格式返回，如：\n"
            f'[{{"theme": "XX", "count": N, "description": "..."}}]'
        )

        content = self._llm_call(prompt, max_tokens=1000, temperature=0.2)
        if content:
            try:
                json_match = re.search(r'\[.*\]', content, re.DOTALL)
                if json_match:
                    return json.loads(json_match.group())
            except:
                pass
            return [{"theme": "LLM 返回格式异常", "count": 0, "description": content[:200]}]

        return []

    # ---------- 工具 ----------

    def _parse_count(self, text) -> int:
        """
        解析互动数，兼容各种格式
        '1.2万' → 12000, '52' → 52, '赞' → 0, None → 0
        """
        if text is None:
            return 0
        text = str(text).strip()
        if not text:
            return 0
        # 去除常见干扰文字
        text = re.sub(r'[^0-9.万]', '', text)
        if not text:
            return 0
        if "万" in text:
            try:
                return int(float(text.replace("万", "")) * 10000)
            except ValueError:
                return 0
        try:
            return int(float(text))
        except ValueError:
            return 0
