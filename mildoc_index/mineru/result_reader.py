import json
import logging
import zipfile

from mildoc_index.parser.parser_schema import DocumentBlock, ParserDocument


logger = logging.getLogger(__name__)
LAYOUT_BLOCK_TYPES = {"header", "footer", "page_number", "aside_text"}


def _join_text_fields(item: dict, *field_names: str) -> str:
    parts = []
    for name in field_names:
        value = item.get(name)
        if isinstance(value, list):
            parts.extend(value)
        else:
            parts.append(value)

    return "\n".join(part.strip() for part in parts if isinstance(part, str) and part.strip())


def read_parser_result(zip_file_path: str) -> ParserDocument:
    """将 MinerU 的内容列表转换成项目的文档块。"""
    with zipfile.ZipFile(zip_file_path, "r") as archive:
        content_files = [
            name for name in archive.namelist() if name.endswith("_content_list.json")
        ]
        if len(content_files) != 1:
            raise ValueError(f"压缩包中未找到唯一的内容文件: {zip_file_path}")
        raw_blocks = json.loads(archive.read(content_files[0]))

    blocks: list[DocumentBlock] = []
    heading_path: list[str] = []
    for item in raw_blocks:
        raw_type = item.get("type")
        if raw_type in LAYOUT_BLOCK_TYPES:
            continue

        if raw_type in {"text", "page_footnote", "ref_text"}:
            content = _join_text_fields(item, "text")
            block_type = "text"
            if content and raw_type == "text" and (item.get("text_level") or 0) > 0:
                block_type = "heading"
                heading_path = [content]
        elif raw_type == "table":
            block_type = "table"
            content = _join_text_fields(item, "table_caption", "table_body", "table_footnote")
        elif raw_type == "equation":
            block_type = "formula"
            content = _join_text_fields(item, "text")
        elif raw_type in {"image", "chart"}:
            block_type = "image"
            content = _join_text_fields(
                item, f"{raw_type}_caption", "content", f"{raw_type}_footnote"
            )
        elif raw_type == "code":
            block_type = "text"
            content = _join_text_fields(item, "code_caption", "code_body", "code_footnote")
        else:
            logger.warning(
                "跳过未支持的 MinerU 块类型 %r（原始页索引 %r）",
                raw_type,
                item.get("page_idx"),
            )
            continue

        if content:
            blocks.append(
                DocumentBlock(
                    block_index=len(blocks),
                    block_type=block_type,
                    content=content,
                    page_number=item["page_idx"] + 1,
                    heading_path=heading_path.copy(),
                )
            )

    return ParserDocument(
        parser_name="mineru",
        blocks=blocks,
        full_text="\n".join(block.content for block in blocks),
    )
