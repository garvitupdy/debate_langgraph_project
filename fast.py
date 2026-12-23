import json
from typing import Any, Dict, Iterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from langchain_core.messages import AIMessageChunk

from graph import create_debate_graph

STREAMING_AGENT_NODES = {"pro", "con"}

app = FastAPI(
    title="AI Debate Arena API",
    description="FastAPI backend for running the Pro, Con, and Judge agents via LangGraph.",
)


class DebateRequest(BaseModel):
    topic: str = Field(..., min_length=1, description="The debate topic to evaluate and argue.")


def _serialize(obj: Any) -> Any:
    """Recursively converts Pydantic models and containers into JSON-serializable values."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if isinstance(obj, dict):
        return {k: _serialize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_serialize(item) for item in obj]
    return obj


def _build_initial_state(topic: str) -> Dict[str, Any]:
    """Creates the initial DebateState dictionary for a new debate run."""
    return {
        "topic": topic.strip(),
        "is_debatable": True,
        "rejection_reason": "",
        "current_round": "Round 1",
        "round_count": 1,
        "pro_history": [],
        "con_history": [],
        "verdict": "",
    }


@app.get("/health")
def health_check() -> Dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}


@app.post("/debate")
def run_debate(request: DebateRequest) -> Dict[str, Any]:
    """Executes the full debate graph synchronously and returns the final state."""
    topic = request.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic must not be empty.")

    debate_graph = create_debate_graph()
    result = debate_graph.invoke(_build_initial_state(topic))
    return _serialize(result)


def _extract_token(message_chunk: Any) -> str:
    """Extracts streamable text or structured-output token deltas from an AIMessageChunk."""
    if not isinstance(message_chunk, AIMessageChunk):
        return ""

    content = message_chunk.content
    if isinstance(content, str) and content:
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        text = "".join(parts)
        if text:
            return text

    # Fallback for providers streaming structured output via tool_call_chunks
    tool_chunks = getattr(message_chunk, "tool_call_chunks", None) or []
    args_parts = [
    (tc.get("args") if isinstance(tc, dict) else getattr(tc, "args", "")) or ""
    for tc in tool_chunks
    if (
        (tc.get("args") if isinstance(tc, dict) else getattr(tc, "args", None))
        and (tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)) != "web_search"
    )
]



@app.post("/debate/stream")
def stream_debate(request: DebateRequest) -> StreamingResponse:
    """Streams LangGraph updates and pro/con token chunks as NDJSON events."""
    topic = request.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic must not be empty.")

    debate_graph = create_debate_graph()
    initial_state = _build_initial_state(topic)

    def event_generator() -> Iterator[str]:
        try:
            for mode, chunk in debate_graph.stream(
                initial_state, stream_mode=["updates", "messages"]
            ):
                if mode == "messages":
                    message_chunk, metadata = chunk
                    node_name = (metadata or {}).get("langgraph_node")
                    if node_name not in STREAMING_AGENT_NODES:
                        continue
                    token = _extract_token(message_chunk)
                    if token:
                        yield json.dumps(
                            {"event": "token", "node": node_name, "token": token}
                        ) + "\n"
                elif mode == "updates":
                    for node_name, update_data in chunk.items():
                        yield json.dumps(
                            {
                                "event": "update",
                                "node": node_name,
                                "data": _serialize(update_data),
                            }
                        ) + "\n"
        except Exception as exc:
            yield json.dumps(
                {"event": "error", "node": "error", "data": {"detail": str(exc)}}
            ) + "\n"

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("fast:app", host="127.0.0.1", port=8000, reload=True)
