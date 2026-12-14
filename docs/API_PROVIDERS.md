# API connections

This is the built-in catalog for Tablerond 0.8.2. Choose **Add API**, pick the entry matching your
credential and enter a text model ID from that service. The dialog shows the destination before saving.
Each row links to provider documentation. These are integration targets. Availability depends on your
account, model, region and the API version.

## Model services

| Service | Profile and request details |
| --- | --- |
| [OpenAI](https://platform.openai.com/docs/api-reference/responses/create) | Responses API. Enter an API model ID. |
| [Anthropic](https://platform.claude.com/docs/en/api/messages/create) | Messages API with the Anthropic API key. |
| [Google Gemini](https://ai.google.dev/api/generate-content) | Gemini API key and a bare model ID without the `models/` prefix. |
| [Google Cloud Express](https://docs.cloud.google.com/gemini/platform/models/start/express-mode) | Express mode key and a bare Google publisher model ID. |
| [DeepSeek](https://api-docs.deepseek.com/) | Chat Completions. |
| [Kimi · Moonshot](https://platform.moonshot.ai/docs/api/chat) and [Moonshot CN](https://platform.moonshot.cn/docs/guide/start-using-kimi-api) | Select the global or Chinese endpoint matching your API key. |
| [GLM · Z.ai](https://docs.z.ai/api-reference/llm/chat-completion) and [Zhipu CN](https://docs.bigmodel.cn/api-reference/模型-api/对话补全) | Standard model API. Use a general API key for the selected service. |
| [Qwen](https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope) | Singapore, Beijing or Virginia. Supply the workspace ID for the region and its matching key. |
| [Mistral](https://docs.mistral.ai/api/endpoint/chat) | Chat Completion. |
| [Grok · xAI](https://docs.x.ai/developers/quickstart) | Responses API. |
| [MiniMax](https://platform.minimax.io/docs/api-reference/text-openai-api) | OpenAI-compatible API with a completion token limit. |
| [MiMo · Xiaomi](https://platform.xiaomimimo.com/docs/en-US/usage-guide/passing-back-reasoning_content) | Use the model ID for the MiMo API. Allow room for reasoning tokens. |
| [BytePlus · ModelArk](https://docs.byteplus.com/en/docs/modelark/base-url-and-authentication) | Southeast Asia endpoint. Use a compatible model or endpoint ID. |
| [Baidu · Qianfan](https://cloud.baidu.com/doc/qianfan-api/s/wmwbl48n4) | v2 chat API with a bearer API key. |
| [Tencent · Hunyuan](https://cloud.tencent.com/document/product/1729/111007) | Hunyuan OpenAI-compatible API. |
| [Cohere](https://docs.cohere.com/docs/compatibility-api) | OpenAI compatibility endpoint. |
| [Perplexity](https://docs.perplexity.ai/api-reference/agent-post) | Agent API with an explicit `provider/model`, one step and no tools. |
| [Yandex AI Studio](https://yandex.cloud/en/docs/iam/concepts/authorization/api-key) | Service account API key and a model URI such as `gpt://<folder-id>/yandexgpt/latest`. |
| [GigaChat](https://developers.sber.ru/docs/ru/gigachat/models/gigachat-3-ultra) | Supply the temporary access token without the Bearer prefix. Obtain a fresh token when it expires. TLS verification stays on. |

## Hosted models and gateways

These services may route text to another provider. Review the selected model's data and pricing terms.
For example, [Groq's catalog](https://console.groq.com/docs/models) includes Meta Llama model IDs.

| Service | Profile and request details |
| --- | --- |
| [Azure OpenAI](https://learn.microsoft.com/en-us/azure/foundry/openai/latest) | Resource name, deployment name in the model field and resource API key. |
| [Amazon Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html) | Bedrock API key, region such as `us-east-1` and a model supporting Chat Completions on Bedrock Mantle. |
| [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/) | Account ID, API token and full model ID including the `@cf/` prefix where applicable. |
| [OpenRouter](https://openrouter.ai/docs/api/reference/overview) | Use `provider/model`. The [online search variant](https://openrouter.ai/docs/features/web-search) is blocked. |
| [Groq](https://console.groq.com/docs/api-reference) | Groq model ID and key. |
| [Together AI](https://docs.together.ai/reference/chat-completions-1) | Full hosted model ID. |
| [Fireworks AI](https://docs.fireworks.ai/api-reference/post-chatcompletions) | Full model path such as `accounts/fireworks/models/<model>`. |
| [Cerebras](https://inference-docs.cerebras.ai/api-reference/chat-completions) | Chat Completions with a completion token limit. |
| [NVIDIA NIM](https://docs.api.nvidia.com/nim/reference/meta-llama2-70b-infer) | NVIDIA hosted integration endpoint. |
| [Hugging Face](https://huggingface.co/docs/huggingface_hub/en/guides/inference) | Inference Providers router with an inference token. |
| [DeepInfra](https://deepinfra.com/blog/glm-5-3-model-integration-guide) | OpenAI-compatible inference endpoint. |
| [SiliconFlow](https://docs.siliconflow.com/en/api-reference/chat-completions/chat-completions) | Global API endpoint. |
| [SambaNova](https://docs.sambanova.ai/docs/en/integrations/vscode) | Hosted chat API. |

## Local servers

| Service | Profile and request details |
| --- | --- |
| [Ollama](https://docs.ollama.com/api/chat) | Local model tag at `127.0.0.1:11434`. Uses [num_predict](https://docs.ollama.com/modelfile) and disables streaming. |
| [LM Studio](https://lmstudio.ai/docs/developer/openai-compat) | Local server's model identifier at `127.0.0.1:1234`. OpenAI-compatible chat endpoint. |

Local requests never include a cloud credential. Only use a trusted loopback service with a locally
loaded model. Check [Ollama cloud settings](https://docs.ollama.com/faq) before sending private material.
Tablerond cannot control what the local service itself forwards.

## Troubleshooting

- **401 or 403** — verify the key type, region and model access. CLI subscriptions and API credentials
  are separate. Paste only the credential in the password field.
- **400 or 404** — check the exact model ID, API protocol and deployment name.
- **429** — check the service quota and rate limits. Tablerond never retries automatically.
- **Empty response** — a reasoning model can exhaust its output allowance before returning text.
  Review the allowance and expected cost before starting a new turn.
- **Daily estimate** — prices are manual. The estimate can include a reservation for an interrupted
  request. It excludes extra fees and other applications using the same account.

See the [setup instructions](REFERENCE.md#ai-providers)
for setup, optional OS-protected keys, sharing rules and budgets. The [architecture](ARCHITECTURE.md#direct-api-participants) covers
authorization, accounting and transport.
