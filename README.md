# Information Collection & Analysis Toolkit

A modular collection of scrapers and analyzers for collecting and analyzing content from Chinese social media platforms.

---

## 📂 Structure

```
├── xiaohongshu/          # Xiaohongshu (小红书 / RED) scraper & analyzer
│   ├── main.py           # CLI entry point
│   ├── scraper.py        # Browser automation & data extraction
│   ├── analyze.py        # Statistical & LLM-powered analysis
│   ├── report.py         # Markdown report generation
│   ├── transcribe.py     # Image/video transcription (OCR & ASR)
│   ├── config.py         # Shared data models
│   └── requirements.txt
└── README.md
```

---

## 🚀 Quick Start (Xiaohongshu)

### 1. Install dependencies

```bash
cd xiaohongshu
pip install -r requirements.txt
playwright install chromium
```

### 2. Get your Xiaohongshu cookie

1. Open Chrome, log in to [xiaohongshu.com](https://www.xiaohongshu.com)
2. Press `F12` → `Application` → `Cookies` → `xiaohongshu.com`
3. Copy the entire cookie string (all key=value pairs, semicolon-separated)

### 3. Run a search & analysis

```bash
# Basic mode — just scrape and summarize stats
python main.py --keyword "market sentiment" --cookie "your_cookie_here"

# Intermediate mode — extract tags, keywords, and engagement metrics
python main.py --keyword "market sentiment" --cookie "your_cookie_here" --level intermediate

# Deep mode — LLM-powered thematic analysis
python main.py --keyword "market sentiment" --cookie "your_cookie_here" --level deep

# Stratified sampling — scrape across general/popular/latest sort modes
python main.py --keyword "A股" --cookie "your_cookie_here" --stratify --max-posts 12 --level deep
```

### 4. Save cookie to a file (optional)

```bash
echo "your_cookie_here" > ~/.xhs_cookie.txt
python main.py --keyword "funds" --cookie-file ~/.xhs_cookie.txt --level deep
```

---

## 📖 Usage Guide

### CLI Arguments

| Argument | Default | Description |
|----------|---------|-------------|
| `--keyword` | (required) | Search keyword |
| `--cookie` | `""` | Xiaohongshu login cookie |
| `--cookie-file` | `""` | Path to file containing cookie |
| `--max-posts` | `20` | Maximum posts to collect |
| `--sort` | `general` | Sort mode: `general` / `popular` / `latest` |
| `--level` | `intermediate` | Analysis depth: `basic` / `intermediate` / `deep` |
| `--output` | auto-generated | Output markdown file path |
| `--llm-key` | `DEEPSEEK_API_KEY` env var | API key for deep analysis (DeepSeek/OpenAI compatible) |
| `--llm-model` | `deepseek-v4-flash` | LLM model name |
| `--headless` | `true` | Headless browser mode |
| `--no-headless` | `false` | Show browser window (useful for debugging) |
| `--stratify` | `false` | Stratified sampling across all sort modes |
| `--samples` | auto (4:3:3) | Custom sample ratios, e.g. `general:10,popular:5,latest:5` |

### Analysis Levels

- **basic** (`--level basic`) — Simple statistics: post count, average likes/collects/comments, top tags
- **intermediate** (`--level intermediate`, default) — Tag frequency analysis, keyword extraction, top posts by engagement, per-sort comparison
- **deep** (`--level deep`) — LLM-powered thematic analysis, sentiment analysis, consensus & divergence identification; requires `DEEPSEEK_API_KEY` env var or `--llm-key` flag

### Stratified Sampling

Without `--stratify`, the scraper uses the `general` sort only. With `--stratify`, it automatically distributes the `--max-posts` budget across three sort modes:

| Sort Mode | Ratio | Description |
|-----------|-------|-------------|
| `general` | 40% | Default ranking (relevance + popularity) |
| `popular` | 30% | Most liked/collected |
| `latest` | 30% | Most recent posts |

This ensures your sample captures both viral content (popular) and emerging trends (latest), while maintaining representative coverage (general).

### LLM-Powered Deep Analysis

When run with `--level deep`, the tool sends post summaries to an LLM (default: DeepSeek V4 Flash) for:

1. **Comprehensive summary** — Key opinions, overall sentiment, consensus & divergence
2. **Theme extraction** — 3-5 latent themes identified from post titles

The LLM model can be overridden with `--llm-model` (any OpenAI-compatible chat model works).

---

## 🏗 Architecture

```
main.py (CLI)
  ├─ Config → config.py
  ├─ Scraper → scraper.py (Playwright browser automation)
  │     ├─ Search API intercept → extracts xsec_token + note IDs
  │     ├─ Detail page navigation → extracts full content
  │     └─ Image/Video capture → downloads media
  ├─ Analyzer → analyze.py
  │     ├─ Statistical analysis (tags, keywords, engagement)
  │     └─ LLM analysis (httpx → DeepSeek/OpenAI API)
  ├─ Transcribe → transcribe.py (OCR + optional ASR)
  └─ Report → report.py (Markdown generation)
```

### Data Flow

1. **Search**: Playwright opens `search_result/?keyword=...`, intercepts the search API JSON response to extract note IDs and `xsec_token` (required for full content access)
2. **Detail**: Navigates to each note's explore URL with `xsec_token`, extracts `__INITIAL_STATE__` JSON for full metadata
3. **Cleanup**: Strips `[话题]` suffixes from hashtags, removes `#` prefixes from labels, splits `#timestamp` fragments from note IDs
4. **Analysis**: Computes statistics, extracts keywords, optionally sends to LLM for deep analysis
5. **Report**: Generates a structured Markdown report with tables, comparisons, and visual summaries

---

## 🧩 Key Features

- **Anti-blocking**: Sets realistic `User-Agent` and viewport; mimics human browsing patterns
- **xsec_token handling**: Extracts security tokens from search API responses for full note access
- **OCR & ASR**: Downloads images and videos for optional transcription (via `transcribe.py`)
- **Stratified sampling**: Ensures diverse data across ranking modes
- **Tag cleanup**: Handles Xiaohongshu's `#tag[话题]` format and deduplication
- **404 / timeout resilience**: Configurable timeouts, graceful fallbacks on failed note fetches

---

## ⚠️ Notes

- A Xiaohongshu account is **required** to use this tool (cookie-based auth)
- Scraping frequency should be moderate to avoid IP/account restrictions
- The LLM deep analysis mode requires a functioning API key with access to the selected model
- This tool is for **personal/educational use**; respect platform Terms of Service

---

## 📦 Dependencies

- Python 3.9+
- `playwright` (browser automation + Chromium binary)
- `httpx` (API calls)
- `Pillow` (image processing)
- `pytesseract` (OCR, optional)
- `openai-whisper` (ASR, optional)

---

## 🔗 See Also

- [book-tools](https://github.com/Hiraethhome2/book-tools) — Douban wishlist scraper & Shanghai Library availability checker
