"""
视频/音频转文字模块 - 基于 mlx-whisper (Apple Silicon 优化)

支持:
  - 从 URL 下载视频
  - ffmpeg 提取音频
  - mlx-whisper 转文字
"""

import logging
import os
import tempfile
import uuid
from typing import Optional

logger = logging.getLogger(__name__)


class VideoTranscriber:
    """视频转文字处理器"""

    def __init__(self, model: str = "base"):
        self.model_name = model
        self._model = None

    def _load_model(self):
        """延迟加载 mlx-whisper 模型"""
        if self._model is None:
            try:
                import mlx_whisper
                logger.info(f"🎤 加载 mlx-whisper 模型: {self.model_name}")
                # mlx-whisper 在第一次调用时自动加载模型
                self._model = mlx_whisper
            except ImportError:
                logger.error("❌ mlx-whisper 未安装，请执行: pip install mlx-whisper")
                raise

    def transcribe(self, video_path: str) -> str:
        """
        将视频文件转录为文字
        video_path: 本地视频文件路径
        返回: 转录文本
        """
        self._load_model()

        audio_path = None
        try:
            # 用 ffmpeg 提取音频
            audio_path = self._extract_audio(video_path)
            if not audio_path:
                return ""

            logger.info(f"🎙️  正在转录音频: {audio_path}")
            result = self._model.transcribe(
                audio_path,
                path_or_hf_repo=self.model_name,
            )
            text = result.get("text", "").strip()
            logger.info(f"📝 转录完成: {len(text)} 字")
            return text

        except Exception as e:
            logger.error(f"❌ 转录失败: {e}")
            return ""
        finally:
            if audio_path and os.path.exists(audio_path):
                try:
                    os.remove(audio_path)
                except OSError:
                    pass

    def transcribe_url(self, video_url: str) -> str:
        """
        从视频 URL 下载并转录
        返回: 转录文本
        """
        if not video_url or video_url.startswith('blob:'):
            logger.warning(f"⚠️  跳过 blob URL（浏览器内部视频），无法下载")
            return ""

        video_path = None
        try:
            video_path = self._download_video(video_url)
            if not video_path:
                return ""
            return self.transcribe(video_path)
        finally:
            if video_path and os.path.exists(video_path):
                try:
                    os.remove(video_path)
                except OSError:
                    pass

    def _extract_audio(self, video_path: str) -> Optional[str]:
        """用 ffmpeg 提取音频为 16kHz WAV"""
        import subprocess

        audio_path = os.path.join(
            tempfile.gettempdir(),
            f"xhs_audio_{uuid.uuid4().hex[:8]}.wav"
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-ar", "16000",       # 16kHz
            "-ac", "1",           # 单声道
            "-sample_fmt", "s16", # 16-bit
            audio_path
        ]

        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=120
            )
            if result.returncode != 0:
                logger.warning(f"⚠️  ffmpeg 警告: {result.stderr[:200]}")
            if os.path.exists(audio_path) and os.path.getsize(audio_path) > 0:
                return audio_path
        except subprocess.TimeoutExpired:
            logger.error("❌ ffmpeg 超时")
        except FileNotFoundError:
            logger.error("❌ ffmpeg 未安装")

        return None

    def _download_video(self, url: str) -> Optional[str]:
        """下载视频到临时文件"""
        import requests

        video_path = os.path.join(
            tempfile.gettempdir(),
            f"xhs_video_{uuid.uuid4().hex[:8]}.mp4"
        )

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Referer": "https://www.xiaohongshu.com/",
        }

        try:
            logger.info(f"⬇️  下载视频: {url[:60]}...")
            resp = requests.get(url, headers=headers, timeout=60, stream=True)
            if resp.status_code == 200:
                with open(video_path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                size_mb = os.path.getsize(video_path) / (1024 * 1024)
                logger.info(f"✅ 视频下载完成: {size_mb:.1f} MB")
                return video_path
            else:
                logger.warning(f"⚠️  视频下载失败: HTTP {resp.status_code}")
        except Exception as e:
            logger.error(f"❌ 视频下载异常: {e}")

        return None
