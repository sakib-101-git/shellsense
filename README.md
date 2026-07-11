# ShellSense

A free, installable CLI tool that explains why your last shell command failed and
suggests a fix -- grounded in your own codebase and a curated bank of common error
patterns, not a generic guess.

Currently built around Bash. Zsh and Windows PowerShell support are planned but not
implemented yet. Not yet published to PyPI -- install from a clone for now.

## What it does

Whenever a command fails in your terminal, ShellSense automatically:

1. Captures the failed command, its exit code, stderr, and working directory.
2. Retrieves relevant context: matching entries from a bundled knowledge base of
   common git/pip/npm/Python/bash errors, and (if you've indexed your project)
   relevant chunks of your own code.
3. Sends that context to a small language model, which writes a short, plain-English
   explanation and suggested fix.
4. Prints it right in your terminal, right after the failure.

This is retrieval-augmented generation (RAG): instead of asking a model to guess at
your error from nothing, it's handed the specific reference material most likely to
be relevant first, so the explanation is grounded rather than generic.

**Nothing here ever costs money.** Retrieval and embeddings always run locally, for
free. Generation uses either a free-tier hosted API (Groq) or a fully local model via
Ollama -- your choice, and it will never ask for a credit card either way.

## Install

```bash
git clone <this-repo>
cd shellsense
./install.sh
```

This installs the Python package (editable, from your clone), pulls the default
offline model if Ollama is present, and wires the hook into `~/.bashrc`. Open a new
terminal afterward to activate it.

Prefer to do it by hand?

```bash
pip install -e .
echo 'source "/path/to/shellsense/hook.sh"' >> ~/.bashrc
```

## Choosing a provider

ShellSense tries Groq first if you've configured an API key, and always falls back to
your local Ollama model if Groq is unreachable, rate-limited, or not configured --
you never end up with no explanation just because one provider is down.

**Offline (Ollama)** -- fully local, no signup, no internet required:

```bash
# install Ollama from https://ollama.com, then:
ollama pull qwen2.5:1.5b
```

**Online (Groq)** -- faster and higher quality, needs a free API key:

```bash
shellsense config --api-key <your-key>   # get one at https://console.groq.com/keys
```

Force one or the other for a single run with `--mode offline` / `--mode online`.

## Usage

Once installed, it just works -- fail a command, read the explanation. A few extra
commands:

```bash
shellsense                # re-explain the most recent failure
shellsense index           # index the current project so explanations can cite your own code
shellsense config --show   # see current config (API key redacted)
```

## Contributing to the error knowledge base

The bundled knowledge base lives at `src/shellsense/error_kb/errors.jsonl`, one JSON
object per line:

```json
{"id": "unique-slug", "category": "git", "signature": "the error text or pattern", "explanation": "what's actually going on", "fix": "the suggested fix", "tags": ["optional", "keywords"]}
```

To add an entry: pick a real error you've hit, fill in all five required fields
(`id`, `category`, `signature`, `explanation`, `fix`), append it as a new line, and
open a PR. The knowledge base is rebuilt automatically the next time it's loaded, so
no other setup is needed.

Enjoy sensing!!
