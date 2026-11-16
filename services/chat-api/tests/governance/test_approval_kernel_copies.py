"""A3 (2026-11-16 design review): the approval kernel exists as five mirrored
copies because service boundaries forbid cross-service imports. Byte equality
is the contract — a drifted copy changes approval semantics per service.

This guard fails CI the moment any copy diverges; sync the copies, do not
exempt them.
"""

import hashlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]

COPIES = [
    "services/common/approval_kernel.py",
    "services/document-parser/app/common/approval_kernel.py",
    "services/chat-api/app/common/approval_kernel.py",
    "services/chat-api/app/governance/approval_kernel.py",
    "services/admin-api/app/common/approval_kernel.py",
]


def test_approval_kernel_copies_are_byte_identical() -> None:
    digests: dict[str, str] = {}
    for rel in COPIES:
        path = REPO_ROOT / rel
        assert path.is_file(), f"approval kernel copy missing: {rel}"
        digests[rel] = hashlib.sha256(path.read_bytes()).hexdigest()

    distinct = set(digests.values())
    assert len(distinct) == 1, (
        "approval_kernel copies drifted; sync every copy: "
        + "; ".join(f"{rel}={digest[:12]}" for rel, digest in digests.items())
    )
