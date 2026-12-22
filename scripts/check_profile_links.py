import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "profile-links.json"
README = ROOT / "README.md"


def main():
    links = json.loads(CONFIG.read_text(encoding="utf-8"))
    readme = README.read_text(encoding="utf-8")

    missing = [name for name, url in links.items() if url not in readme]
    if missing:
        names = ", ".join(missing)
        raise SystemExit(f"README nie zawiera zapisanych linków: {names}")

    replacements = {
        "youtube": "https://www.youtube.com/@etycznyhacker.sh",
        "instagram": "https://www.instagram.com/etycznyhacker.sh",
        "tiktok": "https://www.tiktok.com/@etycznyhacker.sh",
        "linkedin": "https://www.linkedin.com/in/robertbudnik",
    }
    changed = [name for name, url in replacements.items() if url in readme]
    if changed:
        names = ", ".join(changed)
        raise SystemExit(f"README zawiera zastąpione linki główne: {names}")

    print("Linki profilu są zgodne z profile-links.json.")


if __name__ == "__main__":
    main()
