"""Mock de motor genérico para testes offline.

Lê o prompt do último argumento (modo argv) ou do stdin (modo stdin), extrai o
JSON após "INPUT:\\n" e imprime a resposta no formato pedido por FAKE_GENERIC_MODE:
ok | fenced | chatty | garbage | error | sleep.
FAKE_GENERIC_LOG grava o prompt recebido (para conferir system prompt etc.).
"""

import json
import os
import sys
import time


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    prompt = args[-1] if args else sys.stdin.read()
    payload = json.loads(prompt.split("INPUT:\n", 1)[1])

    log = os.environ.get("FAKE_GENERIC_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"prompt": prompt, "payload": payload}, ensure_ascii=False) + "\n")

    mode = os.environ.get("FAKE_GENERIC_MODE", "ok")
    if mode == "error":
        print("authentication failed: invalid api key", file=sys.stderr)
        return 1
    if mode == "garbage":
        print("desculpe, não consegui traduzir")
        return 0
    if mode == "sleep":
        time.sleep(30)

    if payload.get("task") == "glossary":
        terms = [{"source": "WARDEX", "target": "WARDEX"}, {"source": "Jane", "target": "Jane"}]
        print(json.dumps({"terms": terms}, ensure_ascii=False))
        return 0
    out = {"translations": [{"id": c["id"], "text": "GEN " + c["text"]} for c in payload["cues"]]}
    blob = json.dumps(out, ensure_ascii=False)
    if mode == "fenced":
        print(f"```json\n{blob}\n```")
    elif mode == "chatty":
        print(f"Claro! Aqui está:\n{blob}\nQualquer coisa é só pedir.")
    else:
        print(blob)
    return 0


if __name__ == "__main__":
    sys.exit(main())
