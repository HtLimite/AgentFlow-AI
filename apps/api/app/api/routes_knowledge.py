from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import UserContext, require_permission
from app.services.document_parser import DocumentParseError
from app.services.grok_knowledge_service import GrokKnowledgeError, GrokModelUnavailable, ask_grok, list_grok_models
from app.services.knowledge_service import knowledge_service
from app.services.persistent_knowledge_service import is_database_error, persistent_knowledge_service
from app.services.rag_service import rag_service

router = APIRouter()


class KnowledgeBaseCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None


class KnowledgeQueryRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=5, gt=0, le=20)


@router.get("")
async def list_knowledge_bases(_ctx: UserContext = Depends(require_permission("knowledge:read")), session: AsyncSession = Depends(get_db)) -> list[dict[str, object]]:
    try:
        return await persistent_knowledge_service.list_bases(session)
    except Exception as exc:
        if is_database_error(exc):
            return knowledge_service.list_bases()
        raise


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(payload: KnowledgeBaseCreateRequest, _ctx: UserContext = Depends(require_permission("knowledge:manage")), session: AsyncSession = Depends(get_db)) -> dict[str, object]:
    try:
        return await persistent_knowledge_service.create_base(session, payload.name, payload.description)
    except Exception as exc:
        if is_database_error(exc):
            return knowledge_service.create_base(payload.name, payload.description)
        raise


@router.get("/{kb_id}/documents")
async def list_documents(kb_id: int, _ctx: UserContext = Depends(require_permission("knowledge:read")), session: AsyncSession = Depends(get_db)) -> list[dict[str, object]]:
    try:
        return await persistent_knowledge_service.list_documents(session, kb_id)
    except Exception as exc:
        if is_database_error(exc):
            return knowledge_service.list_documents(kb_id)
        raise


@router.post("/{kb_id}/documents")
async def upload_document(kb_id: int, _ctx: UserContext = Depends(require_permission("knowledge:manage")), file: UploadFile = ..., session: AsyncSession = Depends(get_db)) -> dict[str, object]:
    content = await file.read()
    try:
        document = await persistent_knowledge_service.add_document(session, kb_id, file.filename or "untitled.txt", content)
    except DocumentParseError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        if is_database_error(exc):
            try:
                document = knowledge_service.add_document(kb_id, file.filename or "untitled.txt", content)
            except DocumentParseError as parse_exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(parse_exc)) from parse_exc
        else:
            raise
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found")
    return document


@router.post("/{kb_id}/documents/{document_id}/remove")
async def remove_document(kb_id: int, document_id: int, _ctx: UserContext = Depends(require_permission("knowledge:manage")), session: AsyncSession = Depends(get_db)) -> dict[str, object]:
    try:
        removed = await persistent_knowledge_service.remove_document(session, kb_id, document_id)
    except Exception as exc:
        if is_database_error(exc):
            removed = knowledge_service.remove_document(kb_id, document_id)
        else:
            raise
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return {"removed": True, "document_id": document_id}


@router.post("/{kb_id}/query")
async def query_knowledge_base(kb_id: int, payload: KnowledgeQueryRequest, _ctx: UserContext = Depends(require_permission("knowledge:read")), session: AsyncSession = Depends(get_db)) -> dict[str, object]:
    try:
        return await persistent_knowledge_service.answer(session, kb_id=kb_id, question=payload.question, top_k=payload.top_k)
    except Exception as exc:
        if is_database_error(exc):
            return await rag_service.answer(kb_id=kb_id, question=payload.question, top_k=payload.top_k)
        raise


class GrokKnowledgeQueryRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    model_id: int = Field(gt=0)
    confirm_send: Literal[True]


def _require_grok_query(context: UserContext) -> None:
    if not context.can("chat:run"):
        raise HTTPException(status_code=403, detail="Missing permission: chat:run")


@router.get("/grok-models")
async def grok_models(
    context: UserContext = Depends(require_permission("knowledge:read")),
    session: AsyncSession = Depends(get_db),
) -> list[dict[str, object]]:
    _require_grok_query(context)
    try:
        return await list_grok_models(session)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="暂时无法读取 Grok 模型配置。") from exc


@router.post("/{kb_id}/query/grok")
async def query_knowledge_with_grok(
    kb_id: int,
    payload: GrokKnowledgeQueryRequest,
    context: UserContext = Depends(require_permission("knowledge:read")),
    session: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    _require_grok_query(context)
    try:
        return await ask_grok(session, kb_id, payload.model_id, payload.question)
    except GrokModelUnavailable as exc:
        raise HTTPException(status_code=400, detail="请选择启用且指向官方 xAI 接口的 Grok 聊天模型。") from exc
    except GrokKnowledgeError as exc:
        raise HTTPException(status_code=502, detail="Grok 调用失败或未返回有效引用；没有改用其他模型。") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="知识库暂时不可用；未调用 Grok。") from exc
