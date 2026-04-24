#!/usr/bin/env python3
"""
小红书采集分析工具 🐾

使用方法:
  python3 main.py --keyword "市场情绪" --cookie "xxx" --level deep
  python3 main.py --keyword "A股" --cookie "xxx" --stratify --level deep

参数:
  --keyword       搜索关键词（必填）
  --cookie      小红书登录 Cookie（必填）
  --max-posts   最大采集帖子数（默认 20）
  --sort        排序: general(综合) | popular(最热) | latest(最新)（非分片模式用）
  --level       分析深度: basic | intermediate | deep（默认 intermediate）
  --output      输出文件（默认 xhs_report.md）
  --llm-key     DeepSeek/OpenAI API Key（deep 模式需要，默认读 DEEPSEEK_API_KEY 环境变量）
  --llm-model   LLM 模型名（默认 deepseek-v4-flash）
  --headless    无头模式（默认启用）
  --no-headless 显示浏览器界面
  --cookie-file 从文件读取 Cookie
  --stratify    分片抽样：自动按综合/最热/最新各采一批
  --samples     自定义分片配比，如 "general:10,popular:5,latest:5"
"""

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


async def main():
    parser = argparse.ArgumentParser(description="小红书采集分析工具 🐾")
    parser.add_argument("--keyword", required=True, help="搜索关键词")
    parser.add_argument("--cookie", help="小红书登录 Cookie", default="")
    parser.add_argument("--cookie-file", help="从文件读取 Cookie", default="")
    parser.add_argument("--max-posts", type=int, default=20, help="最大采集帖子数")
    parser.add_argument("--sort", default="general",
                        choices=["general", "popular", "latest"],
                        help="排序方式")
    parser.add_argument("--level", default="intermediate",
                        choices=["basic", "intermediate", "deep"],
                        help="分析深度")
    parser.add_argument("--output", default="", help="输出文件")
    parser.add_argument("--llm-key", default="", help="LLM API Key")
    parser.add_argument("--llm-model", default="deepseek-v4-flash", help="LLM 模型")
    parser.add_argument("--headless", action="store_true", default=True,
                        help="无头模式")
    parser.add_argument("--no-headless", action="store_true",
                        help="显示浏览器界面")
    parser.add_argument("--stratify", action="store_true",
                        help="分片抽样：按综合/最热/最新各采一批")
    parser.add_argument("--samples", default="",
                        help="自定义分片配比，例: general:10,popular:5,latest:5")

    args = parser.parse_args()

    # Cookie
    cookie = args.cookie
    if args.cookie_file and os.path.exists(args.cookie_file):
        with open(args.cookie_file) as f:
            cookie = f.read().strip()

    if not cookie:
        logger.error("❌ 必须提供 Cookie（--cookie 或 --cookie-file）")
        logger.error("获取方式: 浏览器登录小红书 → F12 → Application → Cookies → 复制全部")
        sys.exit(1)

    headless = args.headless and not args.no_headless
    output = args.output or f"xhs_{args.keyword}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"

    llm_key = args.llm_key or os.environ.get("DEEPSEEK_API_KEY", "")

    logger.info("=" * 50)
    logger.info(f"📱 小红书采集分析器")
    logger.info(f"🔍 关键词: {args.keyword}")
    logger.info(f"📊 分析深度: {args.level}")
    logger.info(f"📄 输出: {output}")
    logger.info(f"🎯 最大帖子: {args.max_posts}")
    logger.info("=" * 50)

    # ---------- 第一步：采集 ----------
    from scraper import XHSScraper

    logger.info("\n🚀 步骤 1/3: 采集帖子...")
    posts = []
    async with XHSScraper(
        cookie=cookie,
        headless=headless,
    ) as scraper:
        # 搜索（采用分片抽样或单一排序）
        if args.samples:
            # 自定义配比
            dist = {}
            for pair in args.samples.split(","):
                k, v = pair.split(":")
                dist[k.strip()] = int(v.strip())
            search_results = await scraper.stratified_search(
                topic=args.keyword, max_posts=sum(dist.values()), distribution=dist
            )
        elif args.stratify:
            search_results = await scraper.stratified_search(
                topic=args.keyword, max_posts=args.max_posts
            )
        else:
            search_results = await scraper.search(
                topic=args.keyword,
                sort=args.sort,
                max_posts=args.max_posts,
            )

        # 逐个获取详情
        for i, item in enumerate(search_results, 1):
            sort_tag = item.get("sort_source", "")
            tag_str = f" [{sort_tag}]" if sort_tag else ""
            logger.info(f"\n[{i}/{len(search_results)}]{tag_str} 采集帖子详情...")
            detail = await scraper.get_post_detail(item["url"], note_id=item.get("id", ""))
            if detail:
                # 保留分片来源标签
                detail["sort_source"] = item.get("sort_source", "")
                # 如果有视频，转录（跳过 blob URL）
                if detail.get("video") and args.level != "basic":
                    vurl = detail["video"]
                    if vurl and not vurl.startswith("blob:"):
                        logger.info("  🎬 检测到视频，正在转文字...")
                        from transcribe import VideoTranscriber
                        transcriber = VideoTranscriber(model="base")
                        transcript = transcriber.transcribe_url(vurl)
                        if transcript:
                            detail["video_transcript"] = transcript
                            logger.info(f"  📝 视频转录: {len(transcript)} 字")
                    else:
                        logger.info(f"  🎬 视频(blob URL，跳过转录)")

                posts.append(detail)

    if not posts:
        logger.error("❌ 未采集到任何帖子")
        sys.exit(1)

    logger.info(f"\n✅ 步骤 1 完成: 共采集 {len(posts)} 个帖子")

    # ---------- 第二步：分析 ----------
    logger.info("\n📊 步骤 2/3: 分析内容...")
    from analyze import Analyzer

    analyzer = Analyzer(
        level=args.level,
        llm_api_key=llm_key,
        llm_model=args.llm_model,
    )
    analysis = analyzer.analyze(posts)
    logger.info("✅ 步骤 2 完成")

    # ---------- 第三步：生成报告 ----------
    logger.info(f"\n📝 步骤 3/3: 生成报告 ({output})...")
    from report import ReportGenerator

    report = ReportGenerator.generate(
        topic=args.keyword,
        posts=posts,
        analysis=analysis,
        analysis_level=args.level,
    )

    with open(output, "w", encoding="utf-8") as f:
        f.write(report)
    logger.info(f"✅ 步骤 3 完成: 报告已保存至 {output}")

    logger.info(f"\n✨ 全部完成！报告: {output}")


if __name__ == "__main__":
    asyncio.run(main())
