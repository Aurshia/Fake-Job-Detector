from pathlib import Path
from secrets import token_urlsafe

if __name__ == "__main__":
    try:
        with Path(".env").open("x", encoding="utf-8") as environment:
            environment.write(f"JOBSHIELD_API_KEY={token_urlsafe(32)}\n")
    except FileExistsError:
        print("Using the existing .env file.")

