"""Hybrid RAG v5.0 REST API：全库统计、三路混合检索、自定义文档录入与索引热重建。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from server.auth import require_admin
from server.models import User
from server.rag_engine import (
    DOC_TYPE_LABELS,
    RAG_DOCS_DIR,
    build_rag_index,
    get_rag_chunk_detail,
    get_rag_stats,
    get_rag_vector_response,
    hybrid_rag_search,
    ingest_custom_rag_doc,
)

router = APIRouter(prefix="/api/rag", tags=["rag"])


class IngestDocReq(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    content: str = Field(..., min_length=20, max_length=200000)
    filename: str = Field(default="", max_length=100)
    tags: list[str] = Field(default_factory=list)


@router.get("/stats")
def api_rag_stats():
    """公开接口：返回全量 Hybrid RAG 索引统计（14 类数据源分块数、总字符数、向量维度、构建时间与磁盘占用）。"""
    return get_rag_stats()


@router.get("/search")
def api_rag_search(
    q: str = Query(default="", max_length=400),
    doc_types: str = Query(default="", description="逗号分隔的 doc_type 筛选，留空查全量 14 源"),
    top_k: int = Query(default=10, ge=1, le=25),
    include_3d: bool = Query(default=False, description="是否附带查询向量与命中节点的三视图 3D 坐标"),
):
    """公开接口：实时执行三路混合 RAG 检索（SQLite FTS5 BM25 + Sparse TF-IDF + 256维 Dense SVD → RRF 融合）。"""
    types_list = [x.strip() for x in doc_types.split(",") if x.strip()] if doc_types else None
    res = hybrid_rag_search(
        q,
        doc_types=types_list,
        top_k=top_k,
        diversify=not bool(types_list),
        include_3d=include_3d,
    )
    res["doc_type_labels"] = DOC_TYPE_LABELS
    return res


@router.get("/vector_space")
def api_rag_vector_space(request: Request):
    """公开星图；仅缓存与用户无关的投影，每次访问校验索引版本。"""
    body, etag = get_rag_vector_response()
    headers = {"ETag": etag, "Cache-Control": "public, no-cache", "Vary": "Accept-Encoding"}
    validators = {tag.strip() for tag in request.headers.get("if-none-match", "").split(",")}
    if validators.intersection({"*", etag, etag[2:]}):
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


@router.get("/chunk/{chunk_id}")
def api_rag_chunk_detail(
    chunk_id: int,
    neighbors: int = Query(default=8, ge=0, le=20),
):
    """公开接口：读取单个向量节点全文，并实时计算其在 256 维稠密语义空间中的 Top-N 最近邻节点。"""
    det = get_rag_chunk_detail(chunk_id, neighbors=neighbors)
    if not det:
        raise HTTPException(status_code=404, detail=f"未找到向量节点 #{chunk_id}")
    return det


@router.get("/docs")
def api_rag_list_docs():
    """列出 output/rag_docs/ 中的全部深度专题与自定义录入文档。"""
    docs = []
    if RAG_DOCS_DIR.exists():
        for p in sorted(RAG_DOCS_DIR.iterdir()):
            if p.is_file() and not p.name.startswith("_") and p.suffix.lower() in (".md", ".txt", ".json"):
                st = p.stat()
                docs.append({
                    "filename": p.name,
                    "size_bytes": st.st_size,
                    "size_kb": round(st.st_size / 1024.0, 1),
                    "mtime": int(st.st_mtime),
                })
    return {"count": len(docs), "docs": docs}


@router.post("/ingest")
def api_rag_ingest(req: IngestDocReq, _admin: User = Depends(require_admin)):
    """管理员接口：录入一篇新的 PoE2 攻略/PoB 拆解/补丁笔记 Markdown 文档并立即热重建 RAG 索引。"""
    try:
        return ingest_custom_rag_doc(
            title=req.title,
            content=req.content,
            filename=req.filename,
            tags=req.tags,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文档录入与索引重建失败: {e}")


@router.post("/rebuild")
def api_rag_rebuild(_admin: User = Depends(require_admin)):
    """管理员接口：全量热重建 SQLite FTS5 + Sparse TF-IDF + 256维 Dense SVD 混合 RAG 索引。"""
    try:
        stats = build_rag_index()
        return {"ok": True, "stats": stats}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"语义索引重建失败: {e}")
