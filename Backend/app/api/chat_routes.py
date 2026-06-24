"""Chat routes — query the migration agent (both regular and SSE streaming)."""
from __future__ import annotations

import json
import logging
from typing import AsyncGenerator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage

from app.api.schemas import ChatRequest, ChatResponse
from app.services.migration_agent import get_deep_agent
from app.config import logger

router = APIRouter(tags=["chat"])


def _extract_sources(answer: str) -> list[str]:
    """Extract [Source: filename] references from the agent's answer."""
    sources = []
    marker = "[Source: "
    idx = 0
    while True:
        pos = answer.find(marker, idx)
        if pos == -1:
            break
        end = answer.find("]", pos)
        if end == -1:
            break
        source = answer[pos + len(marker):end]
        if source not in sources:
            sources.append(source)
        idx = end
    return sources


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Send a query to the migration agent. The agent uses RAG to search uploaded docs.

    Returns the full answer after the agent completes (non-streaming).
    """
    try:
        agent = get_deep_agent()
        config = {"configurable": {"thread_id": request.session_id or "default"}}

        logger.info(f"Chat query (session={request.session_id}): {request.query[:100]}...")

        result = agent.invoke(
            {"messages": [HumanMessage(content=request.query)]},
            config=config,
        )

        # Extract the last AI message
        messages = result.get("messages", [])
        answer = ""
        for msg in reversed(messages):
            if hasattr(msg, "content") and msg.content and msg.type == "ai":
                answer = msg.content
                break

        if not answer:
            answer = "I couldn't generate a response. Please try rephrasing your question."

        sources = _extract_sources(answer)

        return ChatResponse(
            answer=answer,
            session_id=request.session_id or "default",
            sources=sources,
        )
    except Exception as e:
        logger.error(f"Chat error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Agent error: {e}")


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """Stream the agent's response as Server-Sent Events (SSE).

    Event types:
    - on_chat_model_stream: token chunks
    - on_tool_start: agent is searching documents
    - on_tool_end: search complete
    - done: final marker
    """
    agent = get_deep_agent()
    config = {"configurable": {"thread_id": request.session_id or "default"}}

    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            async for event in agent.astream_events(
                {"messages": [HumanMessage(content=request.query)]},
                config,
                version="v2",
            ):
                event_type = event.get("event")
                data = event.get("data", {})

                if event_type == "on_chat_model_stream":
                    chunk = data.get("chunk")
                    token = chunk.content if chunk and hasattr(chunk, "content") and chunk.content else ""
                    if token:
                        yield f"data: {json.dumps({'event': 'token', 'content': token})}\n\n"

                elif event_type == "on_tool_start":
                    tool_name = event.get("name", "")
                    yield f"data: {json.dumps({'event': 'tool_start', 'tool': tool_name})}\n\n"

                elif event_type == "on_tool_end":
                    tool_name = event.get("name", "")
                    output = data.get("output", "")
                    output_str = str(output)[:500] if output else ""
                    yield f"data: {json.dumps({'event': 'tool_end', 'tool': tool_name, 'preview': output_str})}\n\n"

            yield f"data: {json.dumps({'event': 'done'})}\n\n"
        except Exception as e:
            logger.error(f"Stream error: {e}", exc_info=True)
            yield f"data: {json.dumps({'event': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )