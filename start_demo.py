"""Start the local self-hosted checkout demo with Python's standard library and Docker."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import NamedTemporaryFile


ROOT = Path(__file__).resolve().parent


def main():
    os.chdir(ROOT)
    compose = ["docker", "compose", "--profile", "workbench"]
    subprocess.run([*compose, "version"], check=True)
    if not Path(".env").exists():
        with NamedTemporaryFile(dir=ROOT, prefix=".env.", delete=False) as tmp:
            tmp.write(("FLAGSMITH_DB_PASSWORD=" + secrets.token_hex(24) + "\n"
                       "FLAGSMITH_DJANGO_SECRET=" + secrets.token_hex(48) + "\n").encode())
        try:
            os.link(tmp.name, ".env")
        except FileExistsError:
            pass
        finally:
            Path(tmp.name).unlink()
    Path(".hydra-local").mkdir(exist_ok=True, mode=0o700)
    subprocess.run([*compose, "up", "-d", "--build", "--wait", "--wait-timeout", "300"], check=True)
    subprocess.run([*compose, "run", "--rm", "--no-deps", "-T", "-v", "./.hydra-local:/seed",
                    "workbench", "python", "sandbox_smoke.py", "--compose-demo"], check=True)
    # HYDRA's own control plane: remote config, a segment-targeted release flag and a running experiment.
    subprocess.run([*compose, "run", "--rm", "--no-deps", "-T", "-v", "./.hydra-local:/seed",
                    "workbench", "python", "controlplane.py", "/seed/control-plane.json"], check=True)
    port = subprocess.check_output([*compose, "exec", "-T", "workbench", "printenv", "HYDRA_PORT"], text=True).strip()
    print(f"Open HYDRA at http://127.0.0.1:{int(port)}/")
    print("Select Self-hosted Flagsmith, then Evaluate captured trait variants.")
    print(f"Open http://127.0.0.1:{int(port)}/#experiments for HYDRA's Flagsmith control plane and experiment.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        sys.exit(f"Demo startup failed: {error}. Check Docker Compose, .env and available local ports.")
