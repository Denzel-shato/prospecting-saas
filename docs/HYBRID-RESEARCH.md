# Hybrid research pilot

See [Commercial research](COMMERCIAL-RESEARCH.md) for the compact model and problem-led scan.

The optional model reads first-party website passages before the market scanner discards a site. Existing rules still decide whether to start buyer research. Model findings remain separate and never generate outreach. The purpose of this phase is to measure the quality of both paths.

## What was tested

A development set of 16 constructed cases includes repeated data entry, overbooking, inventory lag, intentional review, resolved problems and an instruction embedded in a web page. The positive label means the situation merits research. None of these cases proves a budget or sale.

| Approach | Useful cases detected / 8 | Weak cases flagged / 8 |
|---|---:|---:|
| Existing rules | 3 | 2 |
| Local model, two passes | 7 | 0 |

The model missed the stock example. The rules caught that case. Taking either result on this sample would recover all eight positives and retain two false positives. This is a small development exercise with author-assigned labels. It cannot predict performance on unseen businesses. [Comparison run](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50607758555)

## Reproduce

Run from pilot. The rule benchmark and audit tools use the standard library.

```bash
python -m vm1.research_eval
```

For optional CPU inference use a separate, adequately provisioned machine. The test runner used Linux, Python 3.11, torch 2.6.0 CPU and transformers 4.51.3. The float32 weights alone require roughly 6 GB. Do not install this configuration on the 4 GB Mac or 1 GB VM. The model is loaded from local files only. The one-time download needs network access and disk space. No model service credentials are needed.

```bash
python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install transformers==4.51.3
python -c "from huggingface_hub import snapshot_download; from vm1.semantic_review import MODEL; snapshot_download(MODEL, local_dir='vm1-data/model', allow_patterns=['*.json','*.safetensors','*.txt'])"
python -m vm1.research_eval --model-dir vm1-data/model
python -m vm1.market_scan --shadow-model vm1-data/model --limit 6 --out vm1-data/scan.json
```

The scan contacts public directories and websites. Model inference runs locally. Use the existing --exclude option for previous outreach. Up to six passages per reachable site are sampled across pages. Long blocks, email-bearing blocks, editorial text and third-party quotes are excluded. Coverage is incomplete. Read eligible and examined alongside each result. The two decisions are separate prompts to the same model, so their errors may be correlated. The model can only select a binary answer. Its findings point to original text. No automated check establishes commercial fit.

## Blind evaluation

```bash
python -m vm1.review_audit vm1-data/scan.json --out vm1-data/labels.json
python -m vm1.review_audit vm1-data/scan.json --labels vm1-data/labels.json --out vm1-data/results.json
```

Between commands, inspect every site in the worksheet without looking at the scan. Mark investigate true or false and give a rationale. For positives, confirm current_problem and supply the exact inspected evidence_url. Leave uncertain cases null. Record scope_supports_floor only when a plausible USD 1,500 project has independent justification, and explain that in scope_basis. Keep all files local. The comparison binds the worksheet to one scan and skips unlabelled rows. Incomplete labels can bias results. Inspect misses before changing the rules or prompts. Use new companies for validation after any tuning.
