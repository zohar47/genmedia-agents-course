# Production AI Agents for Generative Media

My homework and capstone for the DataTalks.Club x Nebius course (2026 cohort).

| Folder | Homework |
|---|---|
| [hw1-gpu-media-worker](hw1-gpu-media-worker) | HW1: GPU Media Worker |
| [hw2-media-agent](hw2-media-agent) | HW2: Media Agent |
| [hw3-batch-factory](hw3-batch-factory) | HW3: Factory Scale Challenge |

## Credits

These files are copied from the [course repo](https://github.com/DataTalksClub/production-ai-agents-for-media-generation) (MIT license):

- **hw1 helpers:** `common.py`, `image.py`, `models.py`, `share_card.py`
- **hw2 helpers:** `gen.py`, `agent_utils.py`, `gpu_utils.py`, `job_gen.py`
- **hw2 lesson notebooks:** `03-gpu-tools.ipynb`, `04-judge-loop.ipynb` (my runs, homework cells and findings added)
- **hw2 test images:** `judge-fixtures/`
- **hw3 orders:** `kids.csv` (the 200-order CSV from `examples/mediafactory/data/`, unchanged)
- **hw3 helpers:** `batch_jobs.py`, `spot_resume.py`, `batch_costs.py`, `module2.py`, `pause_worker.py` (imported from a local clone of the course repo, not copied; `factory.gemma_judge()` adapts `module2.live_judge()` to one system message)
