import json
import os
from urllib.parse import urlsplit

import httpx
from openai import OpenAI

from .telemetry import span


def azure_client():
    endpoint = os.environ.get('AZURE_OPENAI_BASE_URL', '').strip().rstrip('/')
    key = os.environ.get('AZURE_OPENAI_API_KEY', '').strip()
    url = urlsplit(endpoint)
    azure = (url.hostname or '').endswith(('.openai.azure.com', '.services.ai.azure.com', '.cognitiveservices.azure.com'))
    if (not key or not azure or url.scheme != 'https' or url.username or url.password or url.query
            or url.fragment or url.port not in (None, 443) or url.path != '/openai/v1'):
        raise ValueError('Configure the Azure OpenAI v1 endpoint and key')
    return OpenAI(base_url=endpoint + '/', api_key=key, timeout=45, max_retries=0,
                  http_client=httpx.Client(follow_redirects=False, trust_env=False))


def call(client, model, instructions, history, tools, role):
    with span('agent.' + role, kind='llm', **{'gen_ai.request.model': model}) as current:
        result = client.responses.create(model=model, instructions=instructions, input=history, reasoning={'effort':'low'},
                                         tools=tools, tool_choice='required', parallel_tool_calls=False,
                                         include=['reasoning.encrypted_content'], store=False, max_output_tokens=5000)
        if result.usage:
            current.set_attribute('gen_ai.usage.input_tokens', result.usage.input_tokens)
            current.set_attribute('gen_ai.usage.output_tokens', result.usage.output_tokens)
        calls = [item for item in result.output if item.type == 'function_call']
        if result.status != 'completed' or len(calls) != 1:
            raise ValueError('No complete single tool decision')
        invocation = calls[0]
        return result.output, invocation.call_id, invocation.name, json.loads(invocation.arguments)
