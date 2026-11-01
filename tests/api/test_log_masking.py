import logging
import sys

import pytest

from api.log_masking import MaskingFormatter, mask


@pytest.mark.parametrize(
    ("raw", "leaked"),
    [
        ("token sk-ant-oat01-AbC_123-xyz used", "AbC_123"),
        ("Authorization: Bearer abc.def.ghi", "abc.def.ghi"),
        ("api_key=supersecret123 next", "supersecret123"),
        ("JWT_SECRET: hunter2", "hunter2"),
        ("contato: fulano.silva@example.com.br", "fulano.silva"),
        ("key AIzaSyA1234567890abcdefghijklmnopqrstu", "SyA1234567890"),
        ("GET https://x.googleapis.com/v3/videos?id=1&key=secret123", "secret123"),
    ],
)
def test_mask_hides_secrets(raw: str, leaked: str) -> None:
    assert leaked not in mask(raw)


def test_mask_keeps_plain_text() -> None:
    assert mask("worker started ok") == "worker started ok"


def test_formatter_masks_traceback() -> None:
    try:
        raise RuntimeError("failed with sk-ant-api03-LEAKED")
    except RuntimeError:
        record = logging.getLogger("t").makeRecord(
            "t", logging.ERROR, __file__, 1, "boom", (), exc_info=sys.exc_info()
        )
    output = MaskingFormatter("%(message)s").format(record)
    assert "LEAKED" not in output
    assert "sk-ant-***" in output
