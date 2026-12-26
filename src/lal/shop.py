"""Models that are not here yet: a short list to begin with, and the search on Hugging Face. Only the words of a search leave this computer."""
from __future__ import annotations

import http.client
import json
import re
import urllib.parse

from .here import Trouble

FACE, SHELF = "https://huggingface.co", "https://registry.ollama.ai/v2"
# How finely a model is kept, the best trade first. Four bits is what nearly everybody uses at home.
FINE = ("Q4_K_M", "Q4_K_S", "Q4_0", "UD-Q4_K_XL", "IQ4_XS", "IQ4_NL", "Q5_K_M", "Q5_K_S", "Q3_K_M", "Q6_K", "Q8_0", "Q2_K", "F16", "BF16")
MANY = 12
# Sizes in GB, parameters in billions, KB of memory for each token, longest conversation in thousand tokens: read from the models themselves.
KNOWN = [
    {"id": "qwen3:0.6b", "name": "Qwen 3 0.6B", "maker": "Alibaba", "licence": "Apache-2.0",
     "size": .5, "params": .75, "talk": 112, "longest": 40, "can": ["Tools", "Thinking"]},
    {"id": "phi4-mini", "name": "Phi 4 Mini", "maker": "Microsoft", "licence": "MIT",
     "size": 2.5, "params": 3.8, "talk": 128, "longest": 131, "can": ["Tools"]},
    {"id": "qwen3.5:4b", "name": "Qwen 3.5 4B", "maker": "Alibaba", "licence": "Apache-2.0",
     "size": 3.4, "params": 4.7, "talk": 32, "longest": 262, "can": ["Vision", "Tools", "Thinking"]},
    {"id": "ministral-3:8b", "name": "Ministral 3 8B", "maker": "Mistral", "licence": "Apache-2.0",
     "size": 6.0, "params": 8.9, "talk": 136, "longest": 262, "can": ["Vision", "Tools"]},
    {"id": "qwen3.5:9b", "name": "Qwen 3.5 9B", "maker": "Alibaba", "licence": "Apache-2.0",
     "size": 6.6, "params": 9.7, "talk": 32, "longest": 262, "can": ["Vision", "Tools", "Thinking"]},
    {"id": "qwen3:14b", "name": "Qwen 3 14B", "maker": "Alibaba", "licence": "Apache-2.0",
     "size": 9.3, "params": 14.8, "talk": 160, "longest": 40, "can": ["Tools", "Thinking"]},
]


def _get(address, **headers):
    import urllib.request                       # only when somebody searches: it takes a while to load
    try:
        with urllib.request.urlopen(urllib.request.Request(address, headers=headers), timeout=15) as answer:
            return json.load(answer)
    except http.client.HTTPException as error:  # it ended in the middle
        raise OSError(str(error)) from error


def with_names(models):
    """Gives the models that are here their proper names and makers, and adds the known ones that are not. About a damaged one Ollama says nothing, so
    what is known about it comes from here, too."""
    known, always, damaged = {m["id"]: m for m in KNOWN}, ("name", "maker", "licence"), ("talk", "params", "longest", "can")
    mine = [{**m, **{k: v for k, v in known.get(m["id"], {}).items() if k in always or m.get("broken") and k in damaged}} for m in models]
    return mine + [{**m, "have": False} for m in KNOWN if m["id"] not in {one["id"] for one in models}]


def search(words):
    words = " ".join(str(words).split())[:120].removeprefix("https://").removeprefix("huggingface.co/").removeprefix("hf.co/")
    if not words:
        return []
    asked = urllib.parse.urlencode([("search", words), ("filter", "gguf"), ("sort", "downloads"), ("direction", "-1"), ("limit", str(MANY)),
                                    *(("expand[]", part) for part in ("gguf", "downloads", "siblings", "cardData"))])
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as many:
        shelf = many.submit(_shelf, words)
        try:
            found = _get(f"{FACE}/api/models?{asked}")
        except (OSError, ValueError) as error:
            raise Trouble("Hugging Face does not answer. Is this computer online?") from error
        out = [m for m in many.map(_face, found if isinstance(found, list) else []) if m]
        return ([shelf.result()] if shelf.result() else []) + out


def _shelf(words):
    """A model by its exact name in Ollama's own library, such as qwen3:8b."""
    if not (name := re.fullmatch(r"([a-z0-9][\w.-]*)(?::([\w.-]+))?", words)):
        return None
    try:
        layers = _get(f"{SHELF}/library/{name[1]}/manifests/{name[2] or 'latest'}",
                      Accept="application/vnd.docker.distribution.manifest.v2+json")["layers"]
        kinds, size = [str(part.get("mediaType")) for part in layers], sum(part.get("size", 0) for part in layers)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return {"id": words, "name": words, "maker": "Ollama’s library", "size": round(size / 1e9, 1), "have": False,
            "can": ["Vision"] if any("projector" in kind for kind in kinds) else []}


def _face(one):
    """A project on Hugging Face as a model, or None: a project that is made in another way is no reason to show none at all."""
    try:
        return _described(one)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _described(one):
    """The file that suits a home computer best, with its true size."""
    files = {}
    for part in one.get("siblings") or []:
        name = part.get("rfilename", "")
        if name.endswith(".gguf") and "/" not in name and not re.search(r"mmproj|imatrix|-of-\d|draft", name, re.I):
            for fine in FINE:
                if re.search(rf"[-.]{re.escape(fine)}\.gguf$", name, re.I):
                    files.setdefault(fine, name)
    fine = next((f for f in FINE if f in files), None)
    if not fine:
        return None
    sizes = {f["path"]: f.get("size", 0) for f in _get(f"{FACE}/api/models/{urllib.parse.quote(one['id'])}/tree/main")}
    if not (size := sizes.get(files[fine])):
        return None
    eye = min((s for name, s in sizes.items() if re.search(r"mmproj.*F16", name, re.I)), default=0)
    built, maker, plan = one.get("gguf") or {}, one["id"].partition("/")[0], str((one.get("gguf") or {}).get("chat_template", ""))
    licence = (one.get("cardData") or {}).get("license")
    name = one["id"].partition("/")[2].replace("-GGUF", "").replace("-gguf", "")
    return {"id": f"hf.co/{one['id']}:{fine}", "name": name, "maker": maker, "bits": fine,
            "size": round((size + eye) / 1e9, 1), "params": round(built.get("total", 0) / 1e9, 1), "longest": built.get("context_length", 0) // 1000,
            "licence": licence if isinstance(licence, str) else "", "loads": one.get("downloads", 0), "have": False,
            "can": [word for word, on in (("Vision", eye), ("Tools", "tools" in plan), ("Thinking", "think" in plan)) if on]}
