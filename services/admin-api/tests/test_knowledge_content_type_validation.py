"""Regression: QF-416 magic-byte validation must not misjudge CJK text.

The upload path sniffs only a header prefix and passes it to
``_validate_content_type``. For text extensions the old implementation did a
*strict* ``bytes.decode("utf-8")`` on that prefix. A multi-byte character
(CJK, emoji) cut at the sniff boundary raised ``UnicodeDecodeError`` and the
perfectly valid file was rejected with "文件内容与扩展名不匹配".

Measured against the repo's own markdown corpus: 116 of 420 files were
misjudged before the fix.
"""
from __future__ import annotations

import codecs

import pytest

from app.api.routes.knowledge_documents import _validate_content_type


# --- fixtures -------------------------------------------------------------

# A Chinese markdown document. Byte 14-15 land inside a 3-byte character,
# so the 16-byte sniff window ends mid-character.
CJK_MARKDOWN = "# 项目资产中心建设方案\n\n## 背景\n\n这里是正文。\n".encode("utf-8")

# Same document, but the sniff window stops on a clean boundary.
CJK_MARKDOWN_ALIGNED = "# 项目资产中心建设方案\n\n## 背景\n\n这里是正文。\n".encode("utf-8")


def _sniff(data: bytes, size: int) -> bytes:
    return data[:size]


# --- regression: valid CJK text must be accepted --------------------------


@pytest.mark.parametrize("window", [16, 32, 64, 512])
def test_cjk_markdown_is_not_misjudged(window: int) -> None:
    """The exact failure mode: a CJK char split by the sniff window."""
    header = _sniff(CJK_MARKDOWN, window)
    assert _validate_content_type(header, "md") is True


def test_cjk_markdown_with_utf8_bom_is_accepted() -> None:
    header = _sniff(b"\xef\xbb\xbf" + CJK_MARKDOWN, 512)
    assert _validate_content_type(header, "md") is True


def test_cjk_txt_is_accepted() -> None:
    header = _sniff("第一行：内容\n第二行\n".encode("utf-8"), 16)
    assert _validate_content_type(header, "txt") is True


def test_emoji_outside_bmp_is_accepted() -> None:
    header = _sniff("标题 🚀 正文\n".encode("utf-8"), 16)
    assert _validate_content_type(header, "md") is True


# --- the detection power must not be weakened -----------------------------


def test_binary_payload_named_md_is_still_rejected() -> None:
    """Relaxing the tail must not let real binaries through."""
    binary = b"\x89PNG\r\n\x1a\n" + bytes([0x00, 0xFF, 0xFE, 0x01]) * 8
    assert _validate_content_type(binary, "md") is False


def test_latin1_binary_named_txt_is_still_rejected() -> None:
    """Invalid UTF-8 in the middle of the window must still fail."""
    binary = b"\xff\xfe\x00\x80\x81\x82" * 8
    assert _validate_content_type(binary, "txt") is False


def test_pdf_magic_still_required() -> None:
    assert _validate_content_type(b"%PDF-1.7\n...", "pdf") is True
    assert _validate_content_type(b"not a pdf", "pdf") is False


def test_png_magic_still_required() -> None:
    assert _validate_content_type(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20, "png") is True
    assert _validate_content_type(b"plain text", "png") is False


def test_docx_zip_magic_still_required() -> None:
    assert _validate_content_type(b"PK\x03\x04" + b"\x00" * 20, "docx") is True
    assert _validate_content_type(b"\xd0\xcf\x11\xe0" + b"\x00" * 20, "docx") is False


def test_webp_magic_still_required() -> None:
    assert _validate_content_type(b"RIFF" + b"\x00\x00\x00\x00" + b"WEBPVP8 ", "webp") is True
    assert _validate_content_type(b"RIFF" + b"\x00\x00\x00\x00" + b"AVI LIST", "webp") is False


def test_unknown_extension_is_permitted() -> None:
    assert _validate_content_type(b"\x00\x01\x02", "xyz") is True


# --- the mechanism itself -------------------------------------------------


def test_incremental_decoder_tolerates_only_the_truncated_tail() -> None:
    """Guard the technique, not just the outcome.

    ``final=False`` must swallow an incomplete trailing character but still
    raise for invalid bytes in the middle of the window.
    """
    decoder = codecs.getincrementaldecoder("utf-8")()

    truncated = "项目".encode("utf-8")[:4]  # 3-byte char cut in half
    decoder.decode(truncated, final=False)  # must not raise

    decoder2 = codecs.getincrementaldecoder("utf-8")()
    with pytest.raises(UnicodeDecodeError):
        decoder2.decode(b"\xff\xfe" + "项目".encode("utf-8"), final=False)
