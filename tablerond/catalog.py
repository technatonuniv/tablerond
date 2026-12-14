"""Fixed model endpoints. Profiles can name a deployment, never an arbitrary URL or auth header."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Endpoint:
    name: str
    url: str
    protocol: str = "chat"
    resource: str = ""

    @property
    def local(self):
        return self.url.startswith("http://127.0.0.1:")

    def validate(self, resource: str, model: str):
        resource_pattern = {"": "", "region": r"[a-z]{2}(?:-gov)?-[a-z]+-\d",
                            "account": r"[0-9a-f]{32}", "workspace": LABEL, "azure": LABEL}[self.resource]
        if not isinstance(resource, str) or not re.fullmatch(resource_pattern, resource):
            raise ValueError("invalid API resource")
        # Only Gemini puts the model in a URL. Other protocols put it in a JSON string.
        pattern = r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}" if self.protocol == "gemini" else r"[@a-zA-Z0-9][a-zA-Z0-9._:/@+-]{0,149}"
        if (not isinstance(model, str) or not re.fullmatch(pattern, model) or ".." in model
                or model.startswith(("sk-", "AIza")) or re.search(r":online(?:$|:)", model, re.I) or
                (self.local and re.search(r"[-:]cloud(?:$|:)", model, re.I))):
            raise ValueError("invalid API model")

    def address(self, p):
        self.validate(p["resource"], p["model"])
        return self.url.format(resource=p["resource"], model=p["model"])


LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"


def chat(name, base, protocol="chat", resource=""):
    return Endpoint(name, "https://" + base + "/chat/completions", protocol, resource)


def qwen(region, code):
    return chat("Qwen · " + region, "{resource}." + code + ".maas.aliyuncs.com/compatible-mode/v1", resource="workspace")


ENDPOINTS = {
    "openai": Endpoint("OpenAI", "https://api.openai.com/v1/responses", "responses"),
    "anthropic": Endpoint("Anthropic", "https://api.anthropic.com/v1/messages", "messages"),
    "gemini": Endpoint("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", "gemini"),
    "vertex": Endpoint("Google Cloud · Express", "https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent", "gemini"),
    "deepseek": chat("DeepSeek", "api.deepseek.com"),
    "kimi": chat("Kimi · Moonshot", "api.moonshot.ai/v1"),
    "kimi-cn": chat("Kimi · Moonshot CN", "api.moonshot.cn/v1"),
    "glm": chat("GLM · Z.ai", "api.z.ai/api/paas/v4"),
    "glm-cn": chat("GLM · Zhipu CN", "open.bigmodel.cn/api/paas/v4"),
    "qwen": qwen("Singapore", "ap-southeast-1"),
    "qwen-cn": qwen("Beijing", "cn-beijing"),
    "qwen-us": qwen("Virginia", "us-east-1"),
    "mistral": chat("Mistral", "api.mistral.ai/v1"),
    "grok": Endpoint("Grok · xAI", "https://api.x.ai/v1/responses", "responses"),
    "minimax": chat("MiniMax", "api.minimax.io/v1", "completion"),
    "mimo": chat("MiMo · Xiaomi", "api.xiaomimimo.com/v1", "completion"),
    "byteplus": chat("BytePlus · ModelArk", "ark.ap-southeast.bytepluses.com/api/v3"),
    "baidu": chat("Baidu · Qianfan", "qianfan.baidubce.com/v2"),
    "hunyuan": chat("Tencent · Hunyuan", "api.hunyuan.cloud.tencent.com/v1"),
    "cohere": chat("Cohere", "api.cohere.ai/compatibility/v1"),
    "perplexity": Endpoint("Perplexity", "https://api.perplexity.ai/v1/agent", "responses"),
    "yandex": chat("Yandex AI Studio", "ai.api.cloud.yandex.net/v1"),
    "gigachat": chat("GigaChat", "api.giga.chat/v1"),
    "azure": chat("Azure OpenAI", "{resource}.openai.azure.com/openai/v1", "completion", "azure"),
    "bedrock": chat("Amazon Bedrock", "bedrock-mantle.{resource}.api.aws/v1", resource="region"),
    "cloudflare": chat("Cloudflare Workers AI", "api.cloudflare.com/client/v4/accounts/{resource}/ai/v1", resource="account"),
    "openrouter": chat("OpenRouter", "openrouter.ai/api/v1"),
    "groq": chat("Groq", "api.groq.com/openai/v1", "completion"),
    "together": chat("Together AI", "api.together.ai/v1"),
    "fireworks": chat("Fireworks AI", "api.fireworks.ai/inference/v1"),
    "cerebras": chat("Cerebras", "api.cerebras.ai/v1", "completion"),
    "nvidia": chat("NVIDIA NIM", "integrate.api.nvidia.com/v1"),
    "huggingface": chat("Hugging Face", "router.huggingface.co/v1"),
    "deepinfra": chat("DeepInfra", "api.deepinfra.com/v1/openai"),
    "siliconflow": chat("SiliconFlow", "api.siliconflow.com/v1"),
    "sambanova": chat("SambaNova", "api.sambanova.ai/v1"),
    "ollama": Endpoint("Ollama", "http://127.0.0.1:11434/api/chat", "ollama"),
    "lmstudio": Endpoint("LM Studio", "http://127.0.0.1:1234/v1/chat/completions"),
}


def choices():
    return {key: dict(name=e.name, local=e.local, resource=e.resource, url=e.url) for key, e in ENDPOINTS.items()}
