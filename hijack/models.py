"""Local models through llama.cpp, so the benchmark needs no API key."""

import json

from .agent import call_schema


def chatml(messages: list[dict], no_think: bool) -> str:
    """The chat format of the Qwen models."""
    text = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
    # An empty thinking block is how Qwen3 is told to answer straight away.
    return text + "<|im_start|>assistant\n" + ("<think>\n\n</think>\n\n" if no_think else "")


class LlamaCpp:
    """Any GGUF model that uses the ChatML format, such as Qwen."""

    def __init__(self, path: str, threads: int | None = None):
        from llama_cpp import Llama, LlamaGrammar

        self.llm = Llama(path, n_ctx=4096, n_threads=threads, n_threads_batch=threads, seed=0, verbose=False)
        # The grammar makes invalid JSON impossible, so failures are about
        # judgement rather than formatting.
        self.grammar = LlamaGrammar.from_json_schema(json.dumps(call_schema()), verbose=False)
        self.no_think = "qwen3" in path.lower()

    def reply(self, messages):
        out = self.llm.create_completion(chatml(messages, self.no_think), temperature=0, max_tokens=300,
                                         grammar=self.grammar, stop=["<|im_end|>"])
        return out["choices"][0]["text"]
