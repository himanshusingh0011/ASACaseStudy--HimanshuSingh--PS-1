"""Upload this project to a Hugging Face Space (Docker), which builds and runs it.

    .venv\\Scripts\\python scripts\\deploy_space.py <your-hf-username>/invoice-agent

Sends exactly the files git tracks (plus new files git does not ignore), so .env, local history,
caches and node_modules never leave this machine. Run `hf auth login` once first; the token is
read from there and never printed. Set GEMINI_API_KEY as a secret in the Space's settings.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLOCKED = (".env", ".pem", ".key", "credentials", "secret")   # refuse to upload anything like these

SPACE_HEADER = """---
title: Invoice Agent
emoji: 🧾
colorFrom: indigo
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
short_description: Invoice PDF to a reasoned AP decision. The AI reads; rules decide.
---

"""


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    files = [f for f in out.splitlines() if f and (ROOT / f).is_file()]
    allowed = {".env.example"}                                   # empty placeholders only
    bad = [f for f in files if Path(f).name not in allowed and any(b in Path(f).name.lower() for b in BLOCKED)]
    if bad:
        sys.exit(f"Refusing to upload files that look secret: {bad}")
    return files


def main() -> None:
    if len(sys.argv) != 2 or "/" not in sys.argv[1]:
        sys.exit(__doc__)
    space = sys.argv[1]
    try:
        from huggingface_hub import HfApi
    except ImportError:
        sys.exit("Install the uploader first:  .venv\\Scripts\\python -m pip install huggingface_hub")

    api = HfApi()
    try:
        user = api.whoami()["name"]
    except Exception:
        sys.exit("Not logged in. Run:  .venv\\Scripts\\hf auth login   (paste a token with write access)")

    files = tracked_files()
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for f in files:
            (stage / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / f, stage / f)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        (stage / "README.md").write_text(SPACE_HEADER + readme, encoding="utf-8")   # Spaces read settings from here

        api.create_repo(space, repo_type="space", space_sdk="docker", exist_ok=True, private=False)
        print(f"Uploading {len(files)} files to {space} as {user} …")
        api.upload_folder(folder_path=stage, repo_id=space, repo_type="space",
                          commit_message="Deploy from local checkout")

    owner, name = space.split("/")
    print(f"Done. Build log: https://huggingface.co/spaces/{space}?logs=build")
    print(f"App (once built): https://{owner.lower()}-{name.lower().replace('_', '-')}.hf.space")


if __name__ == "__main__":
    main()
