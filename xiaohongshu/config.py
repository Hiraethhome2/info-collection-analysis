"""
小红书采集分析工具 - 配置模块
"""

import os
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Config:
    """全局配置"""
    # 小红书 Cookie（浏览器登录后复制）
    cookie: str = ""
    
    # 搜索主题
    topic: str = ""
    
    # 最大采集帖子数
    max_posts: int = 20
    
    # 搜索排序方式
    sort: str = "general"  # general(综合) | most_popular(最热) | latest(最新)
    
    # 分析深度: basic | intermediate | deep
    analysis_level: str = "intermediate"
    
    # 输出文件
    output: str = "xhs_report.md"
    
    # Playwright 配置
    headless: bool = True  # 无头浏览器（False 可看运行过程）
    timeout_ms: int = 30000
    
    # LLM 配置（deep 模式需要，可选）
    llm_api_key: str = os.environ.get("OPENAI_API_KEY", "")
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str = "https://api.openai.com/v1"
    
    # 视频处理
    transcribe_video: bool = True
    whisper_model: str = "base"  # tiny/base/small/medium/large
    
    # 已处理的帖子 URL 缓存（避免重复采集）
    visited_urls: set = field(default_factory=set)
