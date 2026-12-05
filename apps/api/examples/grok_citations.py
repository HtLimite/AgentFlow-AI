"""Ask a question about two synthetic documents through the local AgentFlow API."""

import argparse
import json
import os
import re
import sys

import httpx

MODEL = "grok-4.3"
QUESTIONS = {
    "schedule": "When does the Lantern Library book cart leave?",
    "fare": "How much does it cost to use the Lantern Library book cart?",
}
DOCUMENTS = {
    "book-cart.txt": "The Lantern Library book cart leaves at 09:40 every Tuesday.",
    "reading-room.txt": "The Lantern Library reading room opens at 12:30 every Saturday.",
}


def run_demo(client: httpx.Client, provider_id: int, model: str, case: str = "schedule") -> dict:
    question = QUESTIONS[case]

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

    retrieval = request("POST", f"{kb_path}/query", json={"question": question, "top_k": 2})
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
                "Use only the supplied excerpts to answer the question. "
                "Cite the source after a schedule answer using exactly the format "
                "<weekday> <HH:MM> [S#] (English weekday, 24-hour time, single citation). "
                "If the excerpts do not answer the question, reply exactly INSUFFICIENT_EVIDENCE."
            )},
            {"role": "user", "content": json.dumps({"question": question, "sources": sources})},
        ],
    })
    if (completion["mode"], completion["provider_id"], completion["model"]) != ("provider", provider_id, model):
        raise ValueError("Chat did not use the selected provider and model.")
    answer = completion["answer"].strip()
    result = {
        "question": question, "answer": answer, "model": model, "provider_id": provider_id,
        "kb_id": kb["id"], "retrieved_sources": sources, "citations": {},
        "usage": completion["usage"], "latency_ms": completion["latency_ms"],
    }
    if answer == "INSUFFICIENT_EVIDENCE":
        if case == "schedule":
            raise ValueError("The schedule fixture requires a cited answer.")
        return {**result, "status": "insufficient_evidence"}
    labels = re.findall(r"\[([^\[\]]*)\]", answer)
    if not labels or any(label not in sources for label in labels):
        raise ValueError("The answer needs valid source labels from the retrieved excerpts.")
    if case == "fare":
        raise ValueError("The fare fixture requires an insufficient-evidence reply.")
    match = re.fullmatch(r"Tuesday 09:40 \[(S[1-9][0-9]*)\]", answer)
    if not match:
        raise ValueError("The schedule fixture expects exactly Tuesday 09:40 and one citation.")
    label = match.group(1)
    if sources[label]["document"] != "book-cart.txt":
        raise ValueError("The schedule citation must point to book-cart.txt.")
    return {**result, "status": "answered", "citations": {label: sources[label]}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true", help="use synthetic replies in-process")
    mode.add_argument("--provider-id", type=int, help="call this configured xAI provider on the local API")
    mode.add_argument("--live-xai", action="store_true", help="send one real xAI request through the in-process demo")
    parser.add_argument("--allow-billable", action="store_true", help="acknowledge that --live-xai can incur charges")
    parser.add_argument("--case", choices=QUESTIONS, help="offline defaults to both cases; live defaults to schedule")
    parser.add_argument("--model", help=f"live chat model (default: {MODEL})")
    args = parser.parse_args()
    if args.offline and args.model:
        parser.error("--model applies to xAI provider modes")
    if args.live_xai and not args.allow_billable:
        parser.error("--live-xai requires --allow-billable")
    if args.allow_billable and not args.live_xai:
        parser.error("--allow-billable applies only to --live-xai")
    try:
        if args.offline:
            from examples.grok_offline import OFFLINE_PROVIDER_ID, offline_api, synthetic_reply

            with offline_api(synthetic_reply) as client:
                cases = [args.case] if args.case else QUESTIONS
                results = [run_demo(client, OFFLINE_PROVIDER_ID, MODEL, case) for case in cases]
            output = {"mode": "offline_mock", "results": results}
        elif args.live_xai:
            from examples.grok_live import run_live

            credential = os.getenv("XAI_API_KEY", "").strip()
            if not credential:
                raise ValueError("Set XAI_API_KEY in the environment before running --live-xai.")
            output = run_live(credential, args.model or MODEL, args.case or "schedule")
        else:
            with httpx.Client(base_url="http://127.0.0.1:8000", timeout=60, trust_env=False) as client:
                result = run_demo(client, args.provider_id, args.model or MODEL, args.case or "schedule")
            output = {"mode": "configured_provider", **result}
    except (ValueError, httpx.HTTPError) as exc:
        sys.exit(f"Grok citation demo failed: {exc}")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
