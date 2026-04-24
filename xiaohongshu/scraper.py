"""
小红书采集器 - Playwright 浏览器自动化模块

负责:
  1. 通过 Cookie 模拟登录
  2. 搜索主题获取帖子列表
  3. 逐个打开帖子提取文字/图片/视频

策略: 拦截 search/notes API 响应获取 xsec_token，带 token 访问详情页。
"""

import json
import logging
import re
import time
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote

logger = logging.getLogger(__name__)


class XHSScraper:
    """小红书 Playwright 采集器"""

    BASE_URL = "https://www.xiaohongshu.com"
    SEARCH_API_PATTERN = "api/sns/web/v1/search/notes"
    COMMENT_API_PATTERN = "api/sns/web/v2/comment/page"

    def __init__(self, cookie: str, headless: bool = True, timeout_ms: int = 30000):
        self.cookie_str = cookie
        self.headless = headless
        self.timeout = timeout_ms
        self.browser = None
        self.context = None
        self.page = None
        # 搜索结果缓存（来自 API 拦截）
        self._search_api_items: List[Dict] = []
        # 去重用的 note_id 集合
        self._seen_note_ids: set = set()

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, *args):
        await self.stop()

    # ---------- 浏览器生命周期 ----------

    async def start(self):
        """启动浏览器并注入 Cookie"""
        from playwright.async_api import async_playwright

        self._pw = await async_playwright().start()
        self.browser = await self._pw.chromium.launch(
            headless=self.headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ]
        )

        self.context = await self.browser.new_context(
            viewport={"width": 1440, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )

        await self._inject_cookie()

        self.page = await self.context.new_page()
        self.page.set_default_timeout(self.timeout)
        logger.info("✅ 浏览器启动，Cookie 已注入")

    async def stop(self):
        """关闭浏览器"""
        if self.browser:
            await self.browser.close()
        if self._pw:
            await self._pw.stop()
        logger.info("🛑 浏览器已关闭")

    async def _inject_cookie(self):
        """将 Cookie 字符串注入到浏览器上下文"""
        if not self.cookie_str:
            logger.warning("⚠️  未提供 Cookie，可能无法正常访问")
            return

        page = await self.context.new_page()
        await page.goto(self.BASE_URL, wait_until="domcontentloaded")

        cookies = []
        for item in self.cookie_str.split(";"):
            item = item.strip()
            if not item or "=" not in item:
                continue
            name, value = item.split("=", 1)
            cookies.append({
                "name": name.strip(),
                "value": value.strip(),
                "domain": ".xiaohongshu.com",
                "path": "/",
            })

        await self.context.add_cookies(cookies)
        await page.close()
        logger.info(f"🍪 已注入 {len(cookies)} 个 Cookie 条目")

    # ---------- API 响应拦截 ----------

    async def _setup_search_api_capture(self):
        """监听 search/notes API 响应，捕获搜索结果数据"""
        self._search_api_items = []
        self._seen_note_ids = set()

        async def _on_response(response):
            url = response.url
            status = response.status
            if self.SEARCH_API_PATTERN in url and status == 200:
                try:
                    data = await response.json()
                    if data.get("success") and data.get("data"):
                        items = data["data"].get("items", [])
                        for item in items:
                            note_card = item.get("note_card", {})
                            raw_id = item.get("id", "")
                            note_id = raw_id.split("#")[0] if raw_id else ""
                            if not note_id or note_id in self._seen_note_ids:
                                continue
                            self._seen_note_ids.add(note_id)

                            interact = note_card.get("interact_info", {})
                            self._search_api_items.append({
                                "id": note_id,
                                "title": note_card.get("display_title", ""),
                                "author": note_card.get("user", {}).get("nickname", ""),
                                "likes": str(interact.get("liked_count", "")),
                                "collects": str(interact.get("collected_count", "")),
                                "comments": str(interact.get("comment_count", "")),
                                "images": note_card.get("image_list", []),
                                "xsec_token": item.get("xsec_token", ""),
                                "cover": note_card.get("cover", {}).get("url", ""),
                            })
                except Exception as e:
                    logger.debug(f"API 拦截解析失败: {e}")

        # 移除旧的监听，添加新的
        self.page.on("response", _on_response)

    # ---------- 搜索 ----------

    async def search(self, topic: str, sort: str = "general", max_posts: int = 20) -> List[Dict]:
        """
        搜索关键词，返回帖子列表
        sort: general(综合) | most_popular(最热) | latest(最新)
        """
        sort_param = {"general": "general", "most_popular": "popular", "latest": "latest"}.get(sort, "general")
        url = f"{self.BASE_URL}/search_result/?keyword={quote(topic)}&sort={sort_param}&type=general"

        logger.info(f"🔍 搜索: {topic} (排序={sort}, 目标={max_posts}篇)")

        # 设置 API 拦截
        await self._setup_search_api_capture()

        await self.page.goto(url, wait_until="domcontentloaded", timeout=20000)
        # 等搜索结果加载 + API 响应
        try:
            await self.page.wait_for_function(
                """() => document.querySelector('[class*=search-result], [class*=feeds-page], .note-item, .search-result-item') !== null""",
                timeout=8000
            )
        except:
            pass
        await self._random_delay(2.5, 4)

        # 滚动加载更多
        for _ in range(5):
            if len(self._search_api_items) >= max_posts:
                break
            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await self._random_delay(1.5, 3)

        # 从 API 数据构造帖子列表
        posts = []
        seen = set()
        for item in self._search_api_items:
            note_id = item["id"]
            if note_id in seen:
                continue
            seen.add(note_id)

            # 导出链接（带 xsec_token）
            token = item.get("xsec_token", "")
            note_url = f"{self.BASE_URL}/explore/{note_id}"
            if token:
                note_url += f"?xsec_token={token}&xsec_source=pc_search"

            posts.append({
                "id": note_id,
                "url": note_url,
                "title": item["title"],
                "author": item["author"],
                "likes": item["likes"],
                "collects": item["collects"],
                "comments": item["comments"],
                "xsec_token": token,
                "image_count": len(item.get("images", [])),
                "cover": item.get("cover", ""),
            })

            if len(posts) >= max_posts:
                break

        # 给帖子打上来源标签
        for p in posts:
            p["sort_source"] = sort

        logger.info(f"📋 搜索结果: 找到 {len(posts)} 个帖子")
        return posts

    # ---------- 分片抽样搜索 ----------

    async def stratified_search(
        self,
        topic: str,
        max_posts: int = 20,
        distribution: Optional[Dict[str, int]] = None,
    ) -> List[Dict]:
        """
        按多种排序分别采集，覆盖不同维度
        """
        if distribution is None:
            distribution = {
                "general": max(1, int(max_posts * 0.4)),
                "popular": max(1, int(max_posts * 0.3)),
                "latest": max(1, int(max_posts * 0.3)),
            }
            total = sum(distribution.values())
            if total < max_posts:
                distribution["general"] += max_posts - total

        logger.info(f"📊 分片抽样: {distribution}")

        all_posts = []
        seen_ids = set()

        # 先跑所有排序模式，最后再截断
        for sort_mode, count in distribution.items():
            if count <= 0:
                continue
            try:
                # 每种排序多采一些供去重
                posts = await self.search(
                    topic=topic,
                    sort=sort_mode,
                    max_posts=max(10, count * 3),
                )
                taken = 0
                for p in posts:
                    note_id = p.get("id", "")
                    if note_id and note_id not in seen_ids:
                        seen_ids.add(note_id)
                        all_posts.append(p)
                        taken += 1
                        if taken >= count:
                            break
            except Exception as e:
                logger.warning(f"⚠️  {sort_mode} 采集失败: {e}")

        stats = {
            "general": sum(1 for p in all_posts if p.get("sort_source") == "general"),
            "popular": sum(1 for p in all_posts if p.get("sort_source") == "popular"),
            "latest": sum(1 for p in all_posts if p.get("sort_source") == "latest"),
        }
        logger.info(f"📋 分片采集完成: 共 {len(all_posts)} 篇 (综合{stats['general']} + 最热{stats['popular']} + 最新{stats['latest']})")
        return all_posts[:max_posts]

    # ---------- 帖子详情 ----------

    async def get_post_detail(self, url: str, note_id: str = "") -> Optional[Dict]:
        """打开单个帖子，提取完整内容（必须带 xsec_token）"""
        logger.info(f"📄 打开帖子: {url[:100]}...")

        try:
            await self.page.goto(url, wait_until="load", timeout=20000)
            await self._random_delay(2, 4)
        except Exception as e:
            logger.warning(f"⚠️  加载帖子失败: {e}")
            return None

        # 是否 404
        final_url = self.page.url
        if "404" in final_url or "页面不见了" in await self.page.title():
            logger.warning(f"⚠️  帖子无法访问（404），可能 token 失效")
            return None

        detail = await self._extract_page_data(note_id)
        detail["url"] = url

        if detail.get("title"):
            logger.info(f"  → 标题: {detail['title'][:60]}")
            logger.info(f"  → 作者: {detail.get('author', '?')}")
            logger.info(f"  → 文字: {len(detail.get('text', ''))} 字")
            logger.info(f"  → 图片: {len(detail.get('images', []))} 张")
            logger.info(f"  → 视频: {'有' if detail.get('video') else '无'}")
            logger.info(f"  → 互动: 👍{detail.get('likes','?')} ⭐{detail.get('collects','?')} 💬{detail.get('comments','?')}")
            logger.info(f"  → 标签: {detail.get('tags', [])[:5]}")
        else:
            logger.warning(f"⚠️  帖子内容提取不完整")

        return detail

    # ---------- 帖子详情提取 ----------

    async def _extract_page_data(self, note_id: str = "") -> Dict:
        """从 __INITIAL_STATE__.note.noteDetailMap 提取完整帖子数据"""
        result = await self.page.evaluate("""(targetNoteId) => {
            const r = {};

            try {
                const state = window.__INITIAL_STATE__;
                if (!state || !state.note) {
                    return {title: '', author: '', text: '', tags: [], images: [],
                            video: '', likes: '', collects: '', comments: ''};
                }

                const ndm = state.note.noteDetailMap || {};
                // 用传入的 targetNoteId 查找，或取第一个非空 key
                let noteData = null;
                const keys = Object.keys(ndm);
                if (keys.length > 0) {
                    for (const key of keys) {
                        const nd = ndm[key];
                        if (nd && nd.note) {
                            if (key === targetNoteId || key.includes(targetNoteId)) {
                                noteData = nd.note;
                                break;
                            }
                        }
                    }
                    // 没找到精确匹配，取第一个
                    if (!noteData) {
                        for (const key of keys) {
                            const nd = ndm[key];
                            if (nd && nd.note) {
                                noteData = nd.note;
                                break;
                            }
                        }
                    }
                }

                if (!noteData) {
                    return {title: '', author: '', text: '', tags: [], images: [],
                            video: '', likes: '', collects: '', comments: ''};
                }

                // 1. 标题
                r.title = (noteData.title || noteData.displayTitle || '').trim();

                // 2. 作者
                const user = noteData.user || noteData.author || {};
                r.author = user.nickname || user.name || user.nickName || '';

                // 3. 正文
                    r.text = (noteData.desc || noteData.displayDesc || noteData.content || "").trim().replace(/\[话题\]/g, "");

                // 4. 标签（从 tagList 获取）
                const tags = [];
                if (Array.isArray(noteData.tagList)) {
                    noteData.tagList.forEach(tag => {
                        const name = tag.name || tag.tagName || (typeof tag === "string" ? tag : "");
                        if (name) tags.push(name);
                    });
                }
                // 从正文中提取 #标签（先清理 [话题] 后缀）
                if (r.text) {
                    const cleanText = r.text.replace(/\[话题\]/g, "");
                    const hashTags = cleanText.match(/#[^#\s]{1,30}/g);
                    if (hashTags) {
                        hashTags.forEach(h => {
                            const cleaned = h.trim();
                            if (cleaned.length > 1 && !tags.includes(cleaned)) {
                                tags.push(cleaned);
                            }
                        });
                    }
                }
                // 清理残留杂音
                r.tags = tags.map(t => t.replace(/^#/, "").replace(/\[话题\]/g, "")).filter(t => t.length > 1);

                // 5. 图片 URL
                const imageList = noteData.imageList || noteData.images || [];
                r.images = imageList
                    .map(img => {
                        if (typeof img === 'string') return img;
                        return img.url || img.infoList?.[0]?.url || img.original || '';
                    })
                    .filter(Boolean);

                // 6. 视频
                let videoUrl = '';
                const video = noteData.video || noteData.videoInfo || {};
                const media = video.media || video.stream || {};
                videoUrl = media.master_url || video.url || video.mediaUrl || '';
                r.video = videoUrl;

                // 7. 互动数据
                const interact = noteData.interactInfo || noteData.interact_info || {};
                r.likes = String(interact.likedCount !== undefined ? interact.likedCount :
                                 interact.liked_count !== undefined ? interact.liked_count : '');
                r.collects = String(interact.collectedCount !== undefined ? interact.collectedCount :
                                    interact.collected_count !== undefined ? interact.collected_count : '');
                r.comments = String(interact.commentCount !== undefined ? interact.commentCount :
                                    interact.comment_count !== undefined ? interact.comment_count : '');

                return r;
            } catch(e) {
                return {title: '', author: '', text: '', tags: [], images: [],
                        video: '', likes: '', collects: '', comments: '', _error: e.message};
            }
        }""", note_id)

        # 清理
        for k in ["title", "text", "author"]:
            if isinstance(result.get(k), str):
                result[k] = result[k].strip()

        return result

    # ---------- 工具 ----------

    async def _random_delay(self, min_s: float = 1, max_s: float = 3):
        """随机延迟，模拟人类行为"""
        import random
        delay = random.uniform(min_s, max_s)
        await self.page.wait_for_timeout(int(delay * 1000))
