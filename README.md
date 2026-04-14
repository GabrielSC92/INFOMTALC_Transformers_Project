# Predicting UNGA Voting Behaviour with DistilBERT

This repository contains the code, data processing workflow, report, and poster for our INFOMTALC course project at Utrecht University:

**"Predicting United Nations Voting Behaviour via Fine-tuned Transformer Models"**

The project studies whether an encoder-based transformer (DistilBERT) can predict UN General Assembly (UNGA) voting outcomes from:

- country identity,
- resolution title text,
- and speech-derived contextual summaries.

We compare three input strategies:

1. **Title only**
2. **Title + speech summary**
3. **ABC ablation / augmentation** (combinations of country `A`, resolution `B`, summary `C`)

---

## Project Snapshot

- **Task:** 3-class vote prediction (`Y`, `N`, `X`)
- **Model family:** `distilbert-base-uncased` fine-tuning
- **Raw voting data size:** 947,434 entries (UN Dag Hammarskjold Library v5, Feb 2026)
- **Speech source:** UN General Debate Corpus (1946-2025)
- **Best setup:** ABC input strategy (most balanced confusion matrix across classes)

From the reported experiments:

- `Y` and `N` are predicted strongly (around 0.91 class accuracy in the best setup)
- `X` (non-voting) remains hardest, but improves versus baselines in the ABC setup

---

## Repository Structure

```text
.
|- data/
|  |- voting-data/
|  |  |- 2026_02_06_ga_voting.csv
|  |  |- 2026_02_06_ga_voting.md
|  |- speaker-data/
|     |- README.txt
|     |- UNGDC_1946-2025/TXT/...
|
|- database/
|  |- (generated locally, tracked via Git LFS when present)
|
|- db-exports/
|  |- extraction-code.sql
|  |- speech_and_votes__*.csv
|
|- scripts/
|  |- extract_speech_topics.py
|  |- comparison_models.ipynb
|  |- voting_clustering.ipynb
|
|- INFOMTALC - Predicting United Nations Voting Behaviour via Fine-tuned Transformer Model.pdf
|- INFOMTALC_POSTER.pptx
|- requirements.txt
```

---

## Method Overview

### 1) Resolution preprocessing

- Load UNGA voting CSV
- Remove duplicated vote rows (`country`, `session`, `title`)
- Clean administrative suffix patterns in titles (e.g., `: resolution ...`)
- Filter very short titles (length threshold used in project workflow)
- Build model-ready text fields combining country and resolution

### 2) Speech preprocessing and relevance filtering

Implemented in `scripts/extract_speech_topics.py`:

- Load per-country, per-session speech transcripts
- Pre-filter candidate titles using keyword overlap against speech text
- Use local Ollama (`llama3.1:8b`) to:
  - mark relevance per title,
  - generate short neutral summaries for relevant pairs
- Store outputs in SQLite table `speech_summaries` with uniqueness constraints

### 3) Joined modeling dataset

- Export relevant speech-summary rows with `db-exports/extraction-code.sql`
- Join with vote labels
- Build text columns for multiple experimental settings in `scripts/comparison_models.ipynb`

### 4) ABC ablation / augmentation

For each base training row, generate additional variants (label preserved):

- `A` (country only)
- `B` (resolution only, prefixed)
- `AB`
- `AC` (if summary exists)
- `BC` (if summary exists)

This expands training data (reported run): **118,708 -> 712,248** samples.

### 5) Training and evaluation

- Stratified split into train / validation / test
- DistilBERT tokenization (max length 128)
- Weighted loss for class imbalance
- Evaluation via confusion matrices and class-level reports

---

## Clustering / Exploratory Analysis

The notebook `scripts/voting_clustering.ipynb` explores geopolitical structure in vote similarity:

- pairwise voting agreement,
- MDS projection,
- K-means clustering with silhouette analysis.

Reported optimal clustering was around `k = 4` with high separation (silhouette ~0.802), supporting known bloc-like voting patterns.

---

## Quickstart

### Prerequisites

- Python 3.10+ recommended
- Git LFS (required for LFS-tracked files such as large CSV/DB artifacts)
- Optional but recommended for speech pipeline:
  - [Ollama](https://ollama.com/)
  - local model `llama3.1:8b`

### 1) Clone

```bash
git clone <your-repo-url>
cd INFOMTALC_Transformers_Research
```

### 2) Install dependencies

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3) Pull LFS files

```bash
git lfs install
git lfs pull
```

### 4) Run workflow

1. (Optional refresh) Generate/update speech summaries:
   ```bash
   python scripts/extract_speech_topics.py
   ```
2. Open `scripts/comparison_models.ipynb` to train/evaluate model variants.
3. Open `scripts/voting_clustering.ipynb` for similarity + clustering analysis.

---

## Reproducibility Notes

- Some paths and artifacts in notebooks are timestamped (for export snapshots).
- Speech-summary generation depends on local LLM behavior and may vary across runs.
- DistilBERT fine-tuning outcomes may differ slightly with random seeds/hardware.
- Keep train/validation/test separation strict when reproducing ABC augmentation.

---

## Data Sources and Usage

- **UN General Assembly Voting Data (v5, Feb 2026)**  
  UN Dag Hammarskjold Library / United Nations  
  https://digitallibrary.un.org/record/4060887

- **UN General Debate Corpus (1946-2025)**  
  Jankin, Baturo, Dasandi et al.  
  See metadata in `data/speaker-data/README.txt`.

Please follow original licenses/terms of use for both datasets (non-commercial attribution constraints may apply).

---

## Limitations

- Non-voting (`X`) is structurally difficult to predict from text-only signals.
- Speech summaries can carry leakage risk if vote-indicative language appears explicitly.
- Some results depend on available speech-match coverage and preprocessing choices.

---

## Team and Course Context

Developed as part of:

- **MSc Applied Data Science**, Utrecht University
- Course: **Transformers: Applications in Language and Communication (INFOMTALC)**

See the report PDF and poster PPTX in this repository for full methodology, references, and discussion.

---

## Citation (Project)

If you reference this repository, please cite the project report title:

> Predicting United Nations Voting Behaviour via Fine-tuned Transformer Models (INFOMTALC, Utrecht University, 2025-2026).
