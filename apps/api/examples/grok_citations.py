"""Ask a question about two synthetic documents through the local AgentFlow API."""

import argparse
import json
import re
import sys

import httpx

MODEL = "grok-4.3"
QUESTION = "When does the Lantern Library book cart leave?"
DOCUMENTS = {
    "book-cart.txt": "The Lantern Library book cart leaves at 09:40 every Tuesday.",
    "reading-room.txt": "The Lantern Library reading room opens at 12:30 every Saturday.",
}


def run_demo(client: httpx.Client, provider_id: int, model: str) -> dict:
    def request(method: str, path: str, **kwargs):
        response = client.request(method, f"/api/{path}", **kwargs)
        response.raise_for_status()
        return response.json()

    provider = request("GET", f"model-providers/{provider_id}")
    if not provider["enabled"] or provider["base_url"].rstrip("/") != "https://api.x.ai/v1":
        raise ValueError("Select an enabled provider configured with https://api.x.ai/v1.")

    kb = request("POST", "knowledge-bases", json={"name": "Lantern Library (synthetic demo)"})
    kb_path = f"knowledge-bases/{kb['id']}"
    for filename, content in DOCUMENTS.items():
        request("POST", f"{kb_path}/documents", files={"file": (filename, content, "text/plain")})

    retrieval = request("POST", f"{kb_path}/query", json={"question": QUESTION, "top_k": 2})
    sources = {}
    for index, chunk in enumerate(retrieval["citations"], start=1):
        filename = chunk["document"]
        if filename not in DOCUMENTS or chunk["content"] != DOCUMENTS[filename]:
            raise ValueError("Retrieval returned text outside the synthetic fixture.")
        sources[f"S{index}"] = {
            "document": filename, "chunk_index": chunk["chunk_index"], "quote": chunk["content"],
        }
    if not sources:
        raise ValueError("No evidence retrieved. Chat was skipped.")

    completion = request("POST", "chat/completions", json={
        "provider_id": provider_id,
        "model": model,
        "messages": [
            {"role": "system", "content": (
                "Answer the question in one sentence using only the supplied excerpts. "
                "Cite each fact with a source label in brackets, for example [S1]. "
                "If the excerpts do not answer the question, reply exactly INSUFFICIENT_EVIDENCE."
            )},
            {"role": "user", "content": json.dumps({"question": QUESTION, "sources": sources})},
        ],
    })
    if (completion["mode"], completion["provider_id"], completion["model"]) != ("provider", provider_id, model):
        raise ValueError("Chat did not use the selected provider and model.")
    answer = completion["answer"].strip()
    if answer == "INSUFFICIENT_EVIDENCE":
        raise ValueError("The model found insufficient evidence in the supplied excerpts.")
    labels = re.findall(r"\[([^\[\]]*)\]", answer)
    if not labels or any(label not in sources for label in labels):
        raise ValueError("The answer needs valid source labels from the retrieved excerpts.")
    return {
        "question": QUESTION, "answer": answer, "model": model, "provider_id": provider_id,
        "kb_id": kb["id"], "citations": {label: sources[label] for label in labels},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-id", type=int, required=True, help="xAI provider ID in local Settings")
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()
    try:
        with httpx.Client(base_url="http://127.0.0.1:8000", timeout=60, trust_env=False) as client:
            result = run_demo(client, args.provider_id, args.model)
    except (ValueError, httpx.HTTPError) as exc:
        sys.exit(f"Grok citation demo failed: {exc}")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
