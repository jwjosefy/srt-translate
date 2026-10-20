"""Mock executável do `claude -p` para testes offline.

Lê o prompt do último argumento (como o claude real), extrai o JSON após "INPUT:\n"
e devolve um envelope no mesmo formato do real, traduzindo cada cue como "PT <texto>".

Variáveis de ambiente:
  FAKE_CLAUDE_MODE   ok | partial | bad_tags | echo | echo_one | wrong_ids | ratelimit | error | auth |
                     invalid | garbage | sleep          (default: ok)
  FAKE_CLAUDE_CALLS  números das chamadas (1, 2, ...) em que o modo se aplica, ex. "1,2";
                     nas demais, responde ok. Sem a variável, o modo vale sempre.
  FAKE_CLAUDE_LOG    arquivo .jsonl onde cada chamada registra argv e payload
                     (também serve de contador de chamadas).
  FAKE_CLAUDE_COST   custo nominal por chamada (default: 0.001)
"""

import json
import os
import sys
import time


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    prompt = args[-1]
    payload = json.loads(prompt.split("INPUT:\n", 1)[1])

    log = os.environ.get("FAKE_CLAUDE_LOG")
    n = 1
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"argv": args[:-1], "payload": payload}, ensure_ascii=False) + "\n")
        with open(log, encoding="utf-8") as f:
            n = sum(1 for _ in f)

    mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
    calls = os.environ.get("FAKE_CLAUDE_CALLS")
    if calls and n not in {int(x) for x in calls.split(",")}:
        mode = "ok"
    cost = float(os.environ.get("FAKE_CLAUDE_COST", "0.001"))

    def error(status, message):
        print(json.dumps({"type": "result", "subtype": "success", "is_error": True,
                          "api_error_status": status, "total_cost_usd": 0, "result": message}))
        return 1

    if mode == "ratelimit":
        return error(429, "Rate limit reached")
    if mode == "error":
        return error(500, "Internal server error")
    if mode == "auth":
        return error(401, "Invalid API key · Please run /login")
    if mode == "garbage":
        print("isto não é json")
        return 1
    if mode == "sleep":
        time.sleep(30)

    items = [{"id": c["id"], "text": "PT " + c["text"]} for c in payload["cues"]]
    if mode == "partial":
        items = items[:-1]
    elif mode == "bad_tags":
        items = [{"id": t["id"], "text": t["text"].replace("<i>", "").replace("</i>", "")} for t in items]
    elif mode == "echo":  # devolve o texto inalterado (arquivo já no idioma de destino)
        items = [{"id": c["id"], "text": c["text"]} for c in payload["cues"]]
    elif mode == "echo_one":  # só a primeira cue volta inalterada
        items[0] = {"id": items[0]["id"], "text": payload["cues"][0]["text"]}
    elif mode == "wrong_ids":
        items = [{"id": t["id"] + 100000, "text": t["text"]} for t in items]

    out = {"translations": items}
    env = {"type": "result", "subtype": "success", "is_error": False, "api_error_status": None,
           "total_cost_usd": cost, "result": json.dumps(out, ensure_ascii=False)}
    if mode == "invalid":
        env["result"] = "desculpe, não consegui"
    else:
        env["structured_output"] = out
    print(json.dumps(env, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
