"""Pure, dependency-free cleaning and classification for the knowledge matrix.

The public cleaners return plain text. Renderers must HTML-escape it at the
output boundary; no Markdown or caller-provided HTML is trusted as markup.
"""

from __future__ import annotations

import json
import re
from urllib.parse import urlsplit, urlunsplit

DOMAINS = {
    "agent": "🤖 智能体与规划",
    "fusion_vision": "🔬 图像融合与视觉",
    "systems": "⚡ 推理与系统效率",
    "security": "🛡️ 安全与审计",
    "embodied": "🦾 具身与硬件",
    "general": "📌 前沿综合",
}

_LABELS = {
    "policy_agent": "策略模型", "primary_critic": "主评判模型",
    "baseline_critics": "对照评判模型", "benchmarks": "基准测试",
    "benchmark_count": "基准数", "zero_shot_success": "零样本成功率",
    "success_rate": "成功率", "failure_modes": "失败模式",
    "task": "研究任务", "backbone": "方法骨架", "datasets": "数据集 / 场景",
    "sota_summary": "核心结论", "innovation_tags": "创新点",
    "user_rating": "个人标注", "model": "模型", "model_size": "模型规模",
    "training_data": "训练数据", "evaluation": "评估设置", "metric": "评价指标",
    "metrics": "评价指标", "accuracy": "准确率", "latency": "延迟",
    "throughput": "吞吐量", "parameters": "参数量", "num_parameters": "参数量",
    "baseline": "对照方法", "improvement": "提升幅度", "notes": "补充说明",
    "settings": "实验设置", "ablation": "消融实验", "results": "实验结果",
}


def _decoded(value):
    if isinstance(value, str) and value.strip().startswith(("[", "{")):
        try:
            return json.loads(value)
        except (ValueError, TypeError):
            pass
    return value


def plain_text(value) -> str:
    """Remove presentation Markdown without ever promoting input to HTML."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    text = str(value)
    # Render link text as text; links themselves are created from validated URLs.
    text = re.sub(r"!?\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)", r"\1", text)
    text = re.sub(r"\*\*(.*?)\*\*|__(.*?)__", lambda m: m[1] or m[2] or "", text, flags=re.S)
    text = re.sub(r"`+([^`]*?)`+", r"\1", text)
    text = text.replace("**", "").replace("`", "")
    # Plain mathematical titles such as '$z=0-4$' need no Markdown renderer.
    text = re.sub(r"(?<![\\$])\$([A-Za-z][A-Za-z0-9\s=+*/.,^_{}()\-]*)\$(?!\$)", r"\1", text)
    text = re.sub(r"\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\s*[:：]",
                  lambda m: readable_label(m[1]) + "：", text)
    # Some extracted fields consist entirely of an encoded snake_case sentence.
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+){2,}", text.strip()):
        text = text.replace("_", " ")
    return re.sub(r"\s+", " ", text).strip()


def readable_label(key) -> str:
    key = str(key).strip().strip("*`")
    key = re.sub(r"!?\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)", r"\1", key)
    key = key.replace("**", "").replace("`", "")
    if key in _LABELS:
        return _LABELS[key]
    text = re.sub(r"[_-]+", " ", key)
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return text[:1].upper() + text[1:]


def truncate_text(text: str, max_chars: int) -> str:
    """Cut only at a complete word/punctuation boundary, never inside a token.

    An unbreakable first token is represented by an ellipsis; the complete text
    remains available in the details instead of inventing a partial identifier.
    """
    text = text.strip()
    if len(text) <= max_chars:
        return text
    if max_chars < 2:
        return "…" if max_chars else ""
    prefix = text[:max_chars - 1]
    boundaries = []
    for match in re.finditer(r"\s+|[。；，！？、;,:!?]|[.](?!\d)", prefix):
        # A decimal/version or comma-separated number is one token.
        if match[0] in (".", ",") and match.start() and prefix[match.start() - 1].isdigit():
            continue
        boundaries.append(match.start() if match[0].isspace() else match.end())
    if not boundaries:
        return "…"
    cut = boundaries[-1]
    # Do not leave a dangling opening bracket or a TeX command backslash.
    result = text[:cut].rstrip(" ,;:，；：（([{")
    return (result + "…") if result else "…"


def clean_metric_field(value, *, max_items: int = 4, max_chars: int = 180) -> dict:
    """Return a concise preview and the complete, readable, flattened text."""
    flattened: list[tuple[str, str]] = []

    def walk(item, labels=()):
        item = _decoded(item)
        if isinstance(item, dict):
            for key, child in item.items():
                walk(child, (*labels, readable_label(key)))
        elif isinstance(item, (list, tuple)):
            for child in item:
                walk(child, labels)
        else:
            text = plain_text(item)
            if text or labels:
                flattened.append((" · ".join(labels), text or "未提供"))

    walk(value)
    full_text = "\n".join((f"{key}：{text}" if key else text) for key, text in flattened)
    items = [(key, truncate_text(text, max_chars)) for key, text in flattened[:max(0, max_items)]]
    preview = "；".join((f"{key}：{text}" if key else text) for key, text in items)
    if len(flattened) > len(items):
        preview += f"；另 {len(flattened) - len(items)} 项"
    return {"summary": truncate_text(preview, max_chars) or "未提供",
            "items": items, "full_text": full_text or "未提供"}


def _innovation_values(raw) -> list[str]:
    raw = _decoded(raw)
    if isinstance(raw, dict):
        raw = list(raw)
    if not isinstance(raw, (list, tuple)):
        raw = re.split(r"[\n,;，；]+", str(raw or ""))
    result = []
    seen = set()
    for tag in raw:
        text = plain_text(tag)
        text = re.sub(r"[_-]+", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            result.append(text)
    return result


def clean_innovation_tags(raw, max_tags: int = 4) -> tuple[list[str], int]:
    values = _innovation_values(raw)
    tags = [truncate_text(value, 28) for value in values[:max(0, max_tags)]]
    return tags, len(values) - len(tags)


_RULES = {
    "security": r"security|safety|audit|prompt[ -]injection|cyber|incident|安全|审计|攻击|入侵",
    "fusion_vision": r"(?:image|hyperspectral|multispectral)[ -](?:fusion|reconstruction|restoration)|hsi[ -]msi|computer vision|pan[ -]?sharpening|图像融合|光谱融合|高光谱|多光谱|图像重建|图像复原|计算机视觉|配准",
    "embodied": r"\brobot\b|robotic|embodied|hardware|circuit|actuator|具身|机器人|硬件|电路|机械臂",
    "systems": r"compression|kv[ -]cache|cache pressure|quantization|serverless|runtime|serving|scheduler|systems? efficiency|系统效率|系统性能|推理加速|推理效率|缓存|量化|压缩|容量|资源预留",
    "agent": r"\bagents?\b|agentic|planning|reasoning|reinforcement learning|智能体|规划|强化学习",
}


def classify_domain(paper, metrics) -> tuple[str, str]:
    """Classify the paper's own task, ahead of generic tags/transfer proposals."""
    metrics = metrics or {}
    title = plain_text(getattr(paper, "title", ""))
    task = clean_metric_field(metrics.get("task"), max_chars=100000)["full_text"]
    task = re.split(r"[;；]\s*(?:migrat|transfer|迁移|映射)", task, flags=re.I)[0]
    # Negated task disclaimers must not turn robotics/system papers into fusion.
    task = re.sub(r"(?:no|not an?|non)[ -]+image[ -]fusion(?:\s+(?:task|algorithm|paper))?", "", task, flags=re.I)
    task = re.sub(r"(?:非|无|不涉及|未涉及|不是)图像融合(?:算法)?(?:任务|论文|数据集)?", "", task)
    tags = " ".join(_innovation_values(metrics.get("innovation_tags")))
    topics = " ".join(_innovation_values(getattr(paper, "topic_tags_json", "")))
    scores = {}
    primary = {}
    for domain, pattern in _RULES.items():
        primary[domain] = (8 * bool(re.search(pattern, title, re.I)) +
                           4 * bool(re.search(pattern, task, re.I)))
        scores[domain] = primary[domain] + bool(re.search(pattern, tags, re.I))
        # A broad project tag such as 'Agent与图像领域' is not evidence of a task.
        if domain != "agent" and re.search(pattern, topics, re.I):
            scores[domain] += 1
        elif domain == "agent" and task == "未提供" and re.fullmatch(r"agents?|智能体|规划", topics, re.I):
            scores[domain] += 1
    # 'Agent' is a broad umbrella: it must not overrule a security, robotics,
    # fusion or systems task just because the title also contains 'agent'.
    specific = [domain for domain in _RULES if domain != "agent" and primary[domain]]
    if specific:
        domain = max(specific, key=scores.get)
        return domain, DOMAINS[domain]
    if not primary["agent"] and task != "未提供":
        scores["agent"] = 0
    domain = max(scores, key=scores.get)
    if not scores[domain]:
        domain = "general"
    return domain, DOMAINS[domain]


def safe_web_url(value) -> str:
    text = str(value or "").strip()
    if not text or re.search(r"[\s\\<>\x00-\x1f]", text):
        return ""
    try:
        parts = urlsplit(text)
        parts.port  # Validate malformed/non-numeric ports before creating links.
        if parts.scheme.lower() not in ("http", "https") or not parts.hostname or parts.username or parts.password:
            return ""
        return urlunsplit(parts)
    except ValueError:
        return ""


def identify_project_link(value) -> dict[str, str]:
    """Identify actual repositories; arbitrary project/Demo URLs never clone."""
    url = safe_web_url(value)
    result = {"url": url, "kind": "project", "label": "项目主页 / Demo", "name": "", "clone": ""}
    if not url:
        return result
    parts = urlsplit(url)
    host = parts.hostname.lower().removeprefix("www.")
    segments = [s for s in parts.path.strip("/").split("/") if s]
    result["name"] = host
    if host == "huggingface.co":
        result.update(kind="huggingface", label="HuggingFace", name="/".join(segments) or host)
    elif host in ("github.com", "gitlab.com") and len(segments) >= 2:
        if host == "github.com":
            if segments[0].lower() in ("orgs", "topics", "search", "collections", "settings", "marketplace", "features"):
                return result
            segments = segments[:2]
        elif "-" in segments:
            segments = segments[:segments.index("-")]
        if len(segments) < 2 or not all(re.fullmatch(r"[A-Za-z0-9_.-]+", s) and s not in (".", "..") for s in segments):
            return result
        segments[-1] = segments[-1].removesuffix(".git")
        name = "/".join(segments)
        if not segments[-1]:
            return result
        canonical = f"https://{host}/{name}"
        result.update(kind="github" if host == "github.com" else "gitlab",
                      label="GitHub" if host == "github.com" else "GitLab", name=name,
                      clone=f"git clone {canonical}.git")
    return result
