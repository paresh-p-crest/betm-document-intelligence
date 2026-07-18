"""
Phase B, Task 7 (docs/6_TASKS.md): recursively walk a ZIP's contents --
subfolders nested 2+ levels deep (confirmed real, e.g. `Inserts.zip` ->
`Additional Inserts/` -> files), and a ZIP nested inside a ZIP (not seen in
samples, but docs/2_DATA_FLOW.md step 2 requires supporting it) -- and
return every leaf file found, however deep, as (path, bytes) pairs.

This is a building block used by Task 5's extraction dispatcher whenever it
encounters a `.zip`; it doesn't do anything with the file contents itself.
"""
from __future__ import annotations

import zipfile
from io import BytesIO


def walk_zip(data: bytes, path_prefix: str = "") -> list[tuple[str, bytes]]:
    """Recursively expand a zip's bytes into a flat list of (path, bytes).

    `path` carries the full nested provenance, e.g.
    "P1 Inserts_DS9.zip/Additional Inserts/P1-10 Foreign Bidder Insert.docx",
    so a citation can still point back through the nesting to a real file.
    """
    members: list[tuple[str, bytes]] = []
    with zipfile.ZipFile(BytesIO(data)) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            member_path = f"{path_prefix}{info.filename}"
            member_bytes = archive.read(info)
            if member_path.lower().endswith(".zip"):
                members.extend(walk_zip(member_bytes, path_prefix=f"{member_path}/"))
            else:
                members.append((member_path, member_bytes))
    return members
