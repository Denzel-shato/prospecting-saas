# Problem discovery and commercial review

This opt-in research path searches public archive snippets, checks live first-party evidence and prepares commercial questions. It never loads sender credentials, approves campaigns or sends email. Keep all output under the ignored pilot/vm1-data directory. Reports can include private review notes, company names and archived text.

## CPU model choice

The [Linux CPU comparison](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50608505359) used Qwen2.5 Instruct Q4_K_M, two threads, and the same 16 development examples as the original model. Peak resident memory is for Python inference alone.

| Model | Peak KiB | Seconds | Positive cases found | False positives |
|---|---:|---:|---:|---:|
| 0.5B | 653,412 | 21.66 | 8/8 | 4/8 |
| 1.5B | 1,882,400 | 36.96 | 7/8 | 0/8 |

Use the 1.5B model for further testing. It missed the stock disconnect. Both models are untested on the 4 GB Intel Mac. The 1 GB VM cannot accommodate the larger setup. The smaller model leaves little headroom for the OS and other services. Development examples are not live prospects.

The following commands reproduce the compact setup from pilot on a Linux CPU host with Python 3.11, CMake and a C++ compiler, in an isolated environment. The download is a one-time step. Inference uses no remote model API.

```bash
mkdir -p vm1-data
python -m venv vm1-data/research-env
source vm1-data/research-env/bin/activate
CMAKE_BUILD_PARALLEL_LEVEL=3 CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_CUDA=OFF" python -m pip install llama-cpp-python==0.3.16 certifi
curl -fLsS https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf -o vm1-data/model.gguf
echo "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e  vm1-data/model.gguf" | sha256sum -c - && python -m vm1.research_eval --gguf vm1-data/model.gguf
```

Stop if the file differs from the tested download. Use the existing --model-dir option instead of --gguf for the original Transformers setup.

## Run and resume

```bash
python -m vm1.commercial_scan --gguf vm1-data/model.gguf --screen 20 --visit 5 --out vm1-data/run1.json
python -m vm1.commercial_scan --gguf vm1-data/model.gguf --screen 20 --visit 5 --continue-from vm1-data/run1.json --out vm1-data/run2.json
```

Supply --exclude with a private file of previously contacted domains, one per line, on every invocation. The scan rotates through seven queries and screens distinct domains. A rule or model hit can trigger research. Only a passage on the live site may support a finding. A live page can still contain outdated information. Check dates, context, ownership and the actual severity of the issue.

An incomplete archive search saves a partial report and returns nonzero. Respect source rate limits before resuming. A continuation carries pending candidates and unscreened rows forward, skips completed queries and previously visited sites, and writes only the new findings. Keep all report files. This is a checkpoint at the end of a run, not recovery from an interrupted process. A completed search can still have remaining_rows or unchecked candidates.

## Review economics

```bash
python -m vm1.scope_review vm1-data/run1.json --out vm1-data/worksheet.json
python -m vm1.scope_review vm1-data/worksheet.json --assess --out vm1-data/economics.json
```

Fill the worksheet between commands. The model proposes a question and an alternative to custom work. Only mark current_problem, buyer_confirmed and custom_work_justified true after checking those facts. Record the evidence behind each figure in basis. Leave unknowns null. A hold merits particular scrutiny.

Use avoidable hours per month times the cost per hour, plus preventable errors per month times their incremental cost, less added monthly software and operating costs. Avoid counting the same labour twice. Use USD and no more than two decimals. Compare twelve months of that net benefit against project fees of $1,500, $3,000, $5,000 and $10,000. The output is a simple payback screen before implementation costs. It does not establish a budget, willingness to buy or a quote.
