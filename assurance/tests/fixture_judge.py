"""Test-only child bootstrap: real libraries, synthetic HTTP responses, no sockets."""

import json
import os
import runpy
import sys
from unittest.mock import patch

import httpx


judge_script, metric, deployment, scenario = sys.argv[1:]
calls = []
network = []


def deny_network(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        network.append(event)
        raise AssertionError("network forbidden in compatibility test")


def respond(transport, request):
    assert str(request.url) == "https://fixture.openai.azure.com/openai/v1/responses"
    assert request.method == "POST" and request.headers["authorization"] == "Bearer azure-test-only"
    assert "OPENAI_API_KEY" not in os.environ and "OPENAI_BASE_URL" not in os.environ
    body = json.loads(request.read())
    assert set(body) == {"model", "input", "text", "store"}, set(body)
    assert body["model"] == deployment and body["store"] is False
    schema = body["text"]["format"]
    assert schema["type"] == "json_schema" and schema["strict"] is True
    calls.append(schema["name"])
    if scenario == "rate_limited":
        return httpx.Response(429, json={"error": {"message": "SENSITIVE PROVIDER DIAGNOSTIC"}})
    statements = ["Boxes are blue.", "Boxes are round."]
    if schema["name"] in {"Statements", "StatementGeneratorOutput"}:
        output = {"statements": statements}
    elif schema["name"] == "ClaimDecompositionOutput":
        output = {"claims": statements if len(calls) == 1 else statements[:1]}
    elif schema["name"] == "NLIStatementOutput":
        items = statements if len(calls) == 2 else statements[:1]
        output = {"statements": [{"statement": item, "reason": "fixture", "verdict": int(index == 0)}
                                 for index, item in enumerate(items)]}
    elif schema["name"] == "Verdicts":
        output = {"verdicts": [{"verdict": "yes", "reason": None} for _ in statements]}
    else:
        raise AssertionError("unexpected schema")
    if scenario == "empty_verdicts" and schema["name"] in {"Verdicts", "NLIStatementOutput"}:
        output = {next(iter(output)): []}
    return httpx.Response(200, json={
        "id": "resp_fixture", "object": "response", "created_at": 1, "model": deployment,
        "status": "completed", "output": [{"id": "msg_fixture", "type": "message", "role": "assistant",
        "status": "completed", "content": [{"type": "output_text", "text": json.dumps(output), "annotations": []}]}],
    })


if __name__ == "__main__":
    sys.addaudithook(deny_network)
    with patch.object(httpx.HTTPTransport, "handle_request", respond):
        runpy.run_path(judge_script, run_name="__main__")
    expected = {"ragas.faithfulness": ["StatementGeneratorOutput", "NLIStatementOutput"],
                "deepeval.answer_relevancy": ["Statements", "Verdicts"],
                "ragas.factual_correctness": ["ClaimDecompositionOutput", "NLIStatementOutput"] * 2}[metric]
    assert calls == (expected[:1] if scenario == "rate_limited" else expected) and not network
