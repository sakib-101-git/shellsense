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

Needs Python 3.9+ and Bash.

```bash
git clone https://github.com/sakib-101-git/shellsense.git
cd shellsense
./install.sh
```

This installs the Python package into a private virtualenv (`shellsense/.venv`, or
your active virtualenv if you have one), downloads the small local embedding model,
pulls the default offline model if Ollama is present, and wires the hook into
`~/.bashrc`. Open a new terminal afterward to activate it.

On Linux the installer uses the CPU-only build of PyTorch, which is a few hundred MB
instead of several GB; embeddings are tiny and run fine on CPU. Set
`SHELLSENSE_TORCH=default` to get the regular build instead.

Prefer to do it by hand?

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
echo "source \"$PWD/hook.sh\"" >> ~/.bashrc
```

(A plain system-wide `pip install` is refused on recent Ubuntu, Debian and Fedora,
which is why a virtualenv is used. `hook.sh` finds `.venv/bin/shellsense` next to
itself, or any `shellsense` on your `PATH`.)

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

The default Groq model is `openai/gpt-oss-20b`. Groq retires models from time to
time; if yours goes away, ShellSense says so, and you can switch with
`shellsense config --groq-model <model-id>` (current list:
https://console.groq.com/docs/models). The `GROQ_API_KEY` environment variable works
too.

Make one the default for every failure with `shellsense config --mode offline`
(or `online`, or `auto` to go back to Groq-then-Ollama), or force one for a single run
with `shellsense --mode offline` / `--mode online`.

## Usage

Once installed, it just works -- fail a command, read the explanation. A few extra
commands:

```bash
shellsense                 # re-explain the most recent failure
shellsense index           # index the current project so explanations can cite your own code
shellsense config --show   # see current config (API key redacted)
```

A few details:

- Only commands you actually ran are explained. Pressing Enter on an empty prompt
  won't repeat the last explanation, and commands you stop yourself (Ctrl-C, Ctrl-Z)
  aren't treated as failures.
- Repeating the exact same failure is answered from a small local cache, without
  another model call.
- `shellsense index` writes its index to `.shellsense/` in your project, which ignores
  itself, so it never shows up in `git status`.
- To turn ShellSense off for a session, `export SHELLSENSE_DISABLE=1` before your
  `~/.bashrc` sources the hook, or remove the `source .../hook.sh` line to turn it off
  for good.

## Known limitations

- Bash only for now.
- To capture stderr, the hook sends your shell's stderr through `tee`. Output looks
  the same, but some programs switch off colours or progress bars on stderr when it
  isn't a terminal.
- Bash has a single `DEBUG` trap. Tools that also rely on it (such as bash-preexec
  and prompts built on it) and ShellSense will override each other, whichever is
  sourced last.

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

## License

MIT, see [LICENSE](LICENSE).

Enjoy sensing!!
