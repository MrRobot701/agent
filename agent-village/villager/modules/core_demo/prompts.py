from __future__ import annotations

from pathlib import Path


def summarize_folder_task(path: Path) -> str:
    lines = [
        f"Summarize the folder at: {path}",
        "",
        "Use tools to inspect the folder (prefer glob/list_dir + read_file for a few key files).",
        "Then produce:",
        "1) A concise summary of what this project is",
        "2) 3-7 concrete next steps",
        "3) A short list of key files you read",
        "",
        "If you lack info, ask one clarifying question in the final answer.",
    ]
    return "\n".join(lines)
