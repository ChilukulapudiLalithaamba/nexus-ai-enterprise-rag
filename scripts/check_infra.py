"""Static checks for the Docker and Compose configuration.

Docker is not always available (it is not in the audit container), so this script
verifies what can be verified without a daemon:

* both Compose files parse and are structurally sound;
* every service that a service depends on exists, and every volume and network
  it references is declared;
* every ``${VAR}`` in the Compose files is documented in ``.env.example``;
* every ``COPY`` source path in the Dockerfiles exists in the repository;
* every ``--from=<stage>`` reference names a defined build stage;
* each long-running service declares a health check.

It does not prove that an image builds. Only ``docker build`` does that.

Usage::

    python scripts/check_infra.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

COMPOSE_FILES = ("docker-compose.yml", "docker-compose.dev.yml")
DOCKERFILES = (
    "infrastructure/docker/Dockerfile.api",
    "infrastructure/docker/Dockerfile.frontend",
)

# Variables that docker compose itself consumes, so they are allowed to be
# undocumented in .env.example only if listed here.
COMPOSE_BUILTINS = {"COMPOSE_PROJECT_NAME", "COMPOSE_FILE", "COMPOSE_PROFILES"}

failures: list[str] = []
checks = 0


def check(condition: bool, message: str) -> None:
    global checks
    checks += 1
    if not condition:
        failures.append(message)


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ModuleNotFoundError:  # pragma: no cover - dependency is in requirements-dev
        raise SystemExit("pyyaml is required: pip install pyyaml") from None
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise SystemExit(f"{path.name}: expected a mapping at the top level")
    return data


def documented_env_vars() -> set[str]:
    """Every NAME=... mentioned in an example file, including commented lines."""
    names: set[str] = set()
    for relative in (".env.example", "apps/frontend/.env.example"):
        text = (ROOT / relative).read_text(encoding="utf-8")
        names.update(re.findall(r"^#?\s*([A-Z][A-Z0-9_]+)=", text, re.MULTILINE))
    return names


def check_compose() -> None:
    documented = documented_env_vars()
    declared_volumes: set[str] = set()
    declared_networks: set[str] = set()

    for name in COMPOSE_FILES:
        path = ROOT / name
        check(path.exists(), f"{name}: file is missing")
        if not path.exists():
            continue

        text = path.read_text(encoding="utf-8")
        data = load_yaml(path)

        for variable in sorted(set(re.findall(r"\$\{([A-Z0-9_]+)", text))):
            if variable in COMPOSE_BUILTINS:
                continue
            check(
                variable in documented,
                f"{name}: ${{{variable}}} is not documented in .env.example",
            )

        check("version:" not in text, f"{name}: the top-level 'version' key is obsolete")

        services: dict[str, Any] = data.get("services") or {}
        check(bool(services), f"{name}: no services are defined")

        declared_volumes |= set(data.get("volumes") or {})
        declared_networks |= set(data.get("networks") or {})

        for service_name, service in services.items():
            service = service or {}
            check(
                "." not in service_name,
                f"{name}: service '{service_name}' has a dot in its name",
            )

            depends = service.get("depends_on") or {}
            if isinstance(depends, list):
                depends = {name: {} for name in depends}
            for dependency in depends:
                check(
                    dependency in services,
                    f"{name}: '{service_name}' depends on unknown service '{dependency}'",
                )

            for volume in service.get("volumes") or []:
                source = str(volume).split(":", 1)[0]
                if source.startswith(".") or source.startswith("/"):
                    continue
                if source in {"", "~"}:
                    continue
                # A single short segment is a named volume; longer paths are
                # anonymous volumes inside the image (/app/node_modules).
                if "/" in source:
                    continue
                check(
                    source in (data.get("volumes") or {}),
                    f"{name}: volume '{source}' is used by '{service_name}' but not declared",
                )

            for network in service.get("networks") or []:
                check(
                    network in declared_networks,
                    f"{name}: network '{network}' is used by '{service_name}' but not declared",
                )

            build = service.get("build")
            if isinstance(build, dict):
                context = (ROOT / str(build.get("context", "."))).resolve()
                check(context.is_dir(), f"{name}: build context '{context}' is missing")
                dockerfile = build.get("dockerfile")
                if dockerfile:
                    check(
                        (ROOT / str(dockerfile)).is_file(),
                        f"{name}: dockerfile '{dockerfile}' is missing",
                    )
                target = build.get("target")
                if target:
                    defined = re.findall(
                        r"^FROM\s+\S+\s+AS\s+(\S+)$",
                        (ROOT / str(dockerfile)).read_text(encoding="utf-8"),
                        flags=re.MULTILINE | re.IGNORECASE,
                    )
                    check(
                        str(target) in defined,
                        f"{name}: build target '{target}' is not a stage of {dockerfile}",
                    )

            if service.get("profiles"):
                check(
                    isinstance(service["profiles"], list),
                    f"{name}: profiles of '{service_name}' must be a list",
                )

    # Services that stay up must be health-checked so depends_on means something.
    # The check may live in the Compose file or in the image (Dockerfile).
    base = load_yaml(ROOT / "docker-compose.yml")
    for service_name in ("db", "api", "frontend"):
        service = (base.get("services") or {}).get(service_name) or {}
        has_healthcheck = "healthcheck" in service
        build = service.get("build")
        if not has_healthcheck and isinstance(build, dict) and build.get("dockerfile"):
            has_healthcheck = "HEALTHCHECK" in (ROOT / str(build["dockerfile"])).read_text(
                encoding="utf-8"
            )
        check(
            has_healthcheck,
            f"docker-compose.yml: long-running service '{service_name}' has no healthcheck",
        )


def check_dockerfiles() -> None:
    for name in DOCKERFILES:
        path = ROOT / name
        check(path.exists(), f"{name}: file is missing")
        if not path.exists():
            continue

        text = path.read_text(encoding="utf-8")
        # Join escaped newlines so a COPY spread over lines is checked as one line.
        logical = re.sub(r"\\\n\s*", " ", text)

        stages = {
            match.lower() for match in re.findall(r"^FROM\s+\S+\s+AS\s+(\S+)$", text, re.M | re.I)
        }
        check(bool(stages), f"{name}: no multi-stage build")
        check(
            re.search(r"^USER\s+(?!root)\S+", logical, re.M | re.I) is not None,
            f"{name}: no non-root USER",
        )
        check("HEALTHCHECK" in text, f"{name}: no HEALTHCHECK")
        check(
            re.search(r"^STOPSIGNAL\s+SIGTERM", logical, re.M | re.I) is not None,
            f"{name}: no STOPSIGNAL SIGTERM",
        )
        check(
            re.search(r'^CMD\s+\[', logical, re.M) is not None,
            f"{name}: CMD is not in exec form, so the process does not get signals",
        )

        for stage in re.findall(r"--from=([A-Za-z0-9_.-]+)", text):
            check(
                stage.lower() in stages or stage.isdigit(),
                f"{name}: --from={stage} is not a defined stage",
            )

        for line in logical.splitlines():
            if not line.upper().startswith("COPY"):
                continue
            arguments = [part for part in line.split()[1:] if not part.startswith("--")]
            if len(arguments) < 2:
                continue
            sources, destination = arguments[:-1], arguments[-1]
            if destination.startswith("--from"):
                continue
            # Only copies from the build context can be checked against the repo.
            if "--from" in line:
                continue
            for source in sources:
                for candidate in source.replace("\\", "/").split():
                    resolved = (ROOT / candidate).resolve()
                    if any(char in candidate for char in "*?["):
                        check(
                            bool(list(ROOT.glob(candidate))),
                            f"{name}: COPY source '{candidate}' matches nothing",
                        )
                    else:
                        check(
                            resolved.exists(),
                            f"{name}: COPY source '{candidate}' does not exist",
                        )


def main() -> int:
    check((ROOT / ".dockerignore").is_file(), ".dockerignore is missing")
    for ignored in (".env", ".venv", "node_modules", "data"):
        check(
            ignored in (ROOT / ".dockerignore").read_text(encoding="utf-8").split(),
            f".dockerignore does not exclude '{ignored}'",
        )

    check_compose()
    check_dockerfiles()

    for failure in failures:
        print(f"FAIL  {failure}")
    print(f"\n{checks} checks, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
