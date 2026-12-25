#!/usr/bin/env python3
"""Do the AI models we use still exist? What is newer? (CI: model-watch.yml)

  model_watch.py check   exit 1 if a model in use is missing from its catalog
  model_watch.py news    same, plus models published in the last 8 days

Models in use are read from the source (AST, no imports, so CI needs only
httpx) and role env overrides (LLM_ROLE_*, LLM_GATEWAY) are applied like
factory.py does. A provider without key or unreachable is reported as "not
checked" and never fails the run. Public repo: print ids and states only.
"""

from __future__ import annotations

import ast
import os
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
FACTORY = "packages/shared/quiz_shared/llm/factory.py"
SOURCES = [
    FACTORY,
    "apps/quiz-pack-api/app/corpus/qa_gates.py",
    "apps/quiz-pack-api/app/verification/answerability.py",
    "apps/quiz-agent/app/config.py",
    "apps/quiz-agent/app/hot_path_llm.py",
    "apps/quiz-agent/app/translation/translator.py",
    "apps/quiz-agent/app/tts/voices.py",
]
# Always called on the OpenAI API itself (Responses web_search, audio, embeddings).
DIRECT_OPENAI = {
    "FACTCHECK",
    "PINNED_FACTCHECK_MODEL",
    "stt_model",
    "openai_tts_model",
    "OPENAI_DEFAULT_MODEL",
    "FALLBACK_MODEL",
    "EMBED",
}
MODEL_ID = re.compile(r"^[a-z][\w.:/-]*[-\d][\w.:/-]*$")
NEWS_DAYS = 8
KEYS = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "elevenlabs": "ELEVENLABS_API_KEY",
}


def _s(node):
    return (
        node.value
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
        else None
    )


def collect() -> list[dict]:
    """[{id, name, file}] for every model id found in SOURCES, env overrides applied."""
    found, known = [], {}

    def add(name, value, path):
        if (
            value
            and MODEL_ID.match(value)
            and not value.startswith("http")
            and not value.endswith(":")
        ):
            found.append({"id": value, "name": name, "file": path})

    for path in SOURCES:
        tree = ast.parse((ROOT / path).read_text())
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = (
                    node.targets if isinstance(node, ast.Assign) else [node.target]
                )
                name = targets[0].id if isinstance(targets[0], ast.Name) else ""
                top = node in tree.body
                if node.value is None or not name:
                    continue
                if (
                    isinstance(node.value, ast.Call)
                    and getattr(node.value.func, "id", "") == "_role"
                ):
                    a = node.value.args
                    default = _s(a[1]) or known.get(getattr(a[1], "id", ""), "")
                    value = (os.getenv(_s(a[0])) or "").strip() or default
                    known[name] = value
                    add(name, value, path)
                elif _s(node.value) is not None and (
                    "model" in name.lower()
                    or (path == FACTORY and top and name.isupper())
                ):
                    known[name] = _s(node.value)
                    add(name, _s(node.value), path)
            elif (
                isinstance(node, ast.Call)
                and getattr(node.func, "attr", "") == "getenv"
            ):
                if len(node.args) == 2 and "MODEL" in (_s(node.args[0]) or ""):
                    add(_s(node.args[0]), _s(node.args[1]), path)
            elif isinstance(
                node, ast.Dict
            ):  # TTS_LANGUAGE_STYLES: {"model": "eleven_v4"}
                for k, v in zip(node.keys, node.values):
                    if _s(k) == "model":
                        add("tts_language_styles", _s(v), path)
    seen, out = set(), []
    for m in found:
        if (m["id"], m["name"]) not in seen:
            seen.add((m["id"], m["name"]))
            out.append(m)
    return out


def remap_table() -> dict[str, str]:
    for node in ast.parse((ROOT / FACTORY).read_text()).body:
        if (
            isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", "") == "_REMAP_OPENROUTER"
        ):
            return {_s(k): _s(v) for k, v in zip(node.value.keys, node.value.values)}
    raise RuntimeError("_REMAP_OPENROUTER not found in factory.py")


def route(model: dict, remap: dict[str, str], gateway: str) -> tuple[str, str]:
    """(provider catalog, id to look for) — mirrors factory.resolve_model."""
    mid = model["id"]
    if mid.startswith("bedrock:"):
        return "bedrock", mid
    if mid.startswith(("eleven_", "scribe_")):
        return "elevenlabs", mid
    if (
        model["name"] in DIRECT_OPENAI
        or gateway != "openrouter"
        and mid.startswith(("gpt", "text-emb"))
    ):
        return "openai", mid
    # Production sends Claude ids to Anthropic whenever its key is set (anthropic_route).
    if (
        mid.startswith("claude")
        and os.getenv("ANTHROPIC_API_KEY", "").strip()
        and gateway != "session"
    ):
        return "anthropic", mid
    return "openrouter", remap.get(mid, mid)


def fetch(
    provider: str, client: httpx.Client
) -> tuple[dict[str, int | None] | None, str]:
    """{model id: created epoch or None} or (None, reason)."""
    key = os.getenv(KEYS.get(provider, ""), "").strip()
    if provider in KEYS and not key:
        return None, f"no key (secret {KEYS[provider]} missing)"
    if provider == "bedrock":
        return None, "listing needs AWS credentials, not wired"
    try:
        if provider == "openai":
            r = client.get(
                "https://api.openai.com/v1/models",
                headers={"Authorization": f"Bearer {key}"},
            )
            r.raise_for_status()
            return {m["id"]: m.get("created") for m in r.json()["data"]}, "ok"
        if provider == "anthropic":
            r = client.get(
                "https://api.anthropic.com/v1/models?limit=1000",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
            )
            r.raise_for_status()
            return {m["id"]: None for m in r.json()["data"]}, "ok"
        if provider == "openrouter":
            r = client.get("https://openrouter.ai/api/v1/models")
            r.raise_for_status()
            out = {}
            for m in r.json()["data"]:
                for i in {m["id"], m.get("canonical_slug") or m["id"]}:
                    out[i] = m.get("created")
            return out, "ok"
        if provider == "elevenlabs":
            r = client.get(
                "https://api.elevenlabs.io/v1/models", headers={"xi-api-key": key}
            )
            r.raise_for_status()
            return {m["model_id"]: None for m in r.json()}, "ok"
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        return None, f"unreachable: {type(exc).__name__}"
    return None, "unknown provider"


def run(mode: str, client: httpx.Client, now: float | None = None) -> tuple[int, str]:
    gateway = (os.getenv("LLM_GATEWAY") or "direct").strip().lower()
    remap, models = remap_table(), collect()
    catalogs = {
        p: fetch(p, client)
        for p in ("openai", "anthropic", "openrouter", "elevenlabs", "bedrock")
    }
    by_provider: dict[str, list[tuple[dict, str]]] = {}
    for m in models:
        p, lookup = route(m, remap, gateway)
        by_provider.setdefault(p, []).append((m, lookup))
    lines, missing = [f"# Model watch ({mode}), gateway={gateway}", ""], 0
    for p, (cat, why) in catalogs.items():
        used = by_provider.get(p, [])
        lines.append(
            f"## {p}: {'checked' if cat is not None else 'NOT CHECKED, ' + why} ({len(used)} in use)"
        )
        roles: dict[str, list[str]] = {}
        for m, lookup in used:
            roles.setdefault(lookup, []).append(m["name"])
        for lookup, names in sorted(roles.items()):
            state = "?" if cat is None else ("ok" if lookup in cat else "MISSING")
            missing += state == "MISSING"
            lines.append(f"- {lookup} [{', '.join(names)}] {state}")
        if mode == "news" and cat is not None:
            cutoff = (now or time.time()) - NEWS_DAYS * 86400
            new = sorted(i for i, c in cat.items() if c and c >= cutoff)
            lines.append(
                f"New in the last {NEWS_DAYS} days: "
                + (", ".join(new) if new else "none")
            )
        lines.append("")
    if missing:
        lines.append(
            f"::error::{missing} model(s) in use are no longer listed by their provider"
        )
    return (1 if missing else 0), "\n".join(lines)


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    with httpx.Client(timeout=30) as client:
        code, text = run(mode, client)
    print(text)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as f:
            f.write(text + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
