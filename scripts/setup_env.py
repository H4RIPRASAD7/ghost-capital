"""Create backend/.env with a random SECRET_KEY on first run. Leaves an existing .env alone."""
import pathlib, secrets
root = pathlib.Path(__file__).resolve().parent.parent
env, example = root / "backend" / ".env", root / "backend" / ".env.example"
if not env.exists():
    env.write_text(example.read_text().replace("SECRET_KEY=replace-me", f"SECRET_KEY={secrets.token_urlsafe(48)}"))
    print("Created backend/.env")
