#!/bin/zsh
# Phase 2 test_v2 evaluation, local llama.cpp route (METHOD.md "Serving record").
# One run per model: ft (PT + LoRA), it, pt; ft_rag (FT + FINAL v2 retrieval) only when named. Resumable: evaluate.py checkpoints per label.
set -u
L=${LLM_LOCAL:-$HOME/llm-local}
REPO=${0:A:h:h}
SERVER=$L/llama-b12427/llama-b12427/llama-server

serve() {  # serve <model.gguf> <template.jinja> [lora.gguf]
  pkill -f "llama-server.*--port 8080" 2>/dev/null; sleep 2
  local extra=()
  [ -n "${3:-}" ] && extra=(--lora "$3")
  (cd $L && nohup $SERVER -m "$1" "${extra[@]}" --port 8080 -c 4096 -np 1 -t 6 \
     --jinja --chat-template-file "$2" --temp 0 --seed 7 > "server_$LABEL.log" 2>&1 &)
  for i in {1..100}; do curl -s 127.0.0.1:8080/health | grep -q ok && return 0; sleep 3; done
  echo "server did not start for $LABEL"; exit 1
}

run() {  # run <label> <model> <template> [lora]   (KBS / STORED env: retrieval condition)
  LABEL=$1
  echo "== $LABEL start $(date '+%H:%M')"
  serve "$2" "$3" "${4:-}"
  (cd $REPO && ANSWER_BACKEND=llama:http://127.0.0.1:8080 ANSWER_LABEL=$LABEL EVAL_CKPT_TAG=_phase2_$LABEL \
     JOBS_WORKERS=8 uv run python scripts/evaluate.py --kbs ${KBS:-none} ${STORED:+--stored} ${STORED:-} --test data/test_v2.jsonl --tag _phase2_$LABEL)
  echo "== $LABEL done $(date '+%H:%M')"
}

models=("$@"); (( $#models )) || models=(ft it pt)
for m in $models; do
  case $m in
    ft) run ft gguf/gemma-3-4b-pt-Q8_0.gguf ft_chat_template.jinja gguf/yojana-ft-lora-f16.gguf ;;
    it) run it gguf/gemma-3-4b-it-Q8_0.gguf gemma3_chat_template.jinja ;;
    pt) run pt gguf/gemma-3-4b-pt-Q8_0.gguf ft_chat_template.jinja ;;
    ft_rag) KBS=ft_final_v2=data/final_v2.jsonl STORED=results/eval_items_test_v2_final_v2.jsonl:final_v2 \
            run ft_rag gguf/gemma-3-4b-pt-Q8_0.gguf ft_chat_template.jinja gguf/yojana-ft-lora-f16.gguf ;;
  esac
done
pkill -f "llama-server.*--port 8080"
echo "ALL DONE $(date '+%H:%M')"
