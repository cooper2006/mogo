from io import BytesIO

import pytest

from app.core.http_limits import read_bounded


def test_read_bounded_reads_within_limit() -> None:
    assert read_bounded(BytesIO(b"abc"), limit=3) == b"abc"


def test_read_bounded_rejects_oversized_body() -> None:
    with pytest.raises(ValueError, match="exceeds size limit"):
        read_bounded(BytesIO(b"abcd"), limit=3)
