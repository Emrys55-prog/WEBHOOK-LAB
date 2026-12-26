"""Build a shareable ZIP from selected project files only."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    "README.md", "pyproject.toml", "uv.lock", ".python-version", ".gitignore",
    "start.cmd", "start.sh", "scripts/package.py", "tools/cloudflared-quick.yml",
    "docs/SECURITY.md", "docs/RESEARCH.md",
    "sample_payloads/stk_success.json", "sample_payloads/stk_failure.json",
    "tests/receiver.py", "tests/test_app.py", "tests/test_tunnel.py",
    "src/webhook_lab/__init__.py", "src/webhook_lab/config.py",
    "src/webhook_lab/daraja.py", "src/webhook_lab/main.py",
    "src/webhook_lab/store.py", "src/webhook_lab/tunnel.py",
    "src/webhook_lab/static/index.html", "src/webhook_lab/static/app.js",
    "src/webhook_lab/static/styles.css",
]
ENV_TEMPLATE = """APP_NAME="Daraja Webhook Lab"
APP_ENV=development
DATABASE_PATH=./data/webhook_lab.sqlite3
MAX_BODY_BYTES=262144
REPLAY_TARGETS=http://127.0.0.1:9000/hooks/test
SANDBOX_CALLBACK_TOKEN=
LIVE_CALLBACK_TOKEN=
SANDBOX_CONSUMER_KEY=
SANDBOX_CONSUMER_SECRET=
SANDBOX_SHORTCODE=
SANDBOX_PASSKEY=
SANDBOX_CALLBACK_BASE_URL=
"""


def main():
    for name in FILES:
        path = ROOT / name
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise SystemExit(f"Missing or unsafe package file: {name}")
    output_dir = ROOT / "dist"
    output_dir.mkdir(exist_ok=True)
    if output_dir.is_symlink() or not output_dir.resolve().is_relative_to(ROOT):
        raise SystemExit("The output folder must be inside the project.")
    number = 1
    while True:
        suffix = "" if number == 1 else f"-{number}"
        output = output_dir / f"Daraja-Webhook-Lab{suffix}.zip"
        try:
            archive = ZipFile(output, "x", compression=ZIP_DEFLATED)
            break
        except FileExistsError:
            number += 1
    with archive:
        for name in FILES:
            archive.write(ROOT / name, f"Daraja-Webhook-Lab/{name}")
        # Never copy the local .env or a potentially edited .env.example.
        archive.writestr("Daraja-Webhook-Lab/.env.example", ENV_TEMPLATE)
    print(f"Created {output}")
    print("Review the ZIP before sharing. Private .env, data and binaries are excluded.")


if __name__ == "__main__":
    main()
