# HW3: Factory Scale Challenge

One Sana illustration for each of 200 orders, on Spot H100 Jobs (Nebius Serverless AI). One group is stopped on purpose partway through, and a replacement Job finishes it without drawing any saved picture again.

**Idea:** A Gift from Around the World, my HW1 idea with the child added. Each picture shows the child playing with the first gift on their wishlist, wearing a scarf in a country's flag colors, in front of a landmark, with a local dish nearby.

## Files

| File | What it does |
|---|---|
| `kids.csv` | The course's 200-order CSV, unchanged |
| `prepare_orders.py` | Adds `gift`, `country`, `wish`, `greeting` and `prompt` to every row and writes `orders.csv` |
| `factory.py` | The controller: waves of Spot Jobs, the run limits, the interruption and resume, reviews and `summary.json` |
| `hw3.ipynb` | The run, step by step, with outputs |
| `out/` | `summary.json`, run details, the fingerprint snapshots and a contact sheet |

## How it runs

- 8 groups of 25 orders, 2 Spot Jobs at a time. My preemptible quota is 8, but each Job pays its own startup anyway, so more parallel Jobs only save wall time.
- Every Job uses `--preemptible --follows-spot-price`, a 1 hour timeout and no restarts.
- Limits set before launch: budget \$4, deadline 120 minutes from the first submission, minimum judge pass rate 30%. The controller checks them after every wave.
- Group `g03` runs the lesson 3.2 pausing worker. After 5 pictures I cancel it, fingerprint the complete PNGs and give `g03-resume` only the other 20 orders.
- Each saved picture is reviewed by Gemma 3 27B with my brief: the full prompt as the scene, the child must be using the gift, and no lettering or logos.
- Before the run I drew one probe picture (Emma, Italy) to check the prompt and the judge.

## Results

| | |
|---|---|
| Outcome | `acceptance_rate_below_minimum`, the run stopped itself after the second wave |
| Orders with a complete PNG | 100 of 200 (g01 to g04) |
| Judge passes / reviewed | 29 / 100 (29%) |
| Wall time (first submission to the end) | 35.9 min |
| Peak Spot Jobs at once | 2 |
| Estimated cost | \$0.60 (\$0.50 GPU for 5 Jobs incl. the cancelled one, \$0.01 judge, \$0.09 probe) |
| Saved before the stop / drawn on resume | 5 (k51 to k55) / 20 (k56 to k75) |
| Saved pictures drawn again on resume | 0, and the 5 originals kept the same SHA-256 |

![contact sheet](out/contact_sheet.png)

## Findings

The interruption part worked exactly as planned. The pausing worker saved 5 pictures, I cancelled the Job, and the replacement got the other 20. Its own metrics show it drew those 20 and nothing else. The 5 originals kept their fingerprints.

The run did not finish all 200, and I think that is the right result. After the first wave 19 of 50 passed (38%). After the second wave the total was 29 of 100, below my 30% floor, so the controller stopped before renting more GPUs. g01 passed 13 of 25, but g02, g04 and g03-resume were around 20 to 25%.

The judge reasons explain the drop. The biggest one is age. My prompt says "a 15-year-old teenager", and Sana still draws a small storybook child. The later groups have more teenagers, so they failed more. The second reason is a fake signature or logo in a corner. Sana copies the signed corner of picture-book art, and my brief forbids logos. The rest were small misses, like a scarf without one of the flag colors, or a gift held but not used.

Part of this is my brief, not the model. I passed the whole prompt as the scene, so the judge checked the exact age and every flag color. Next time I would describe the age as a stage, add "unsigned" to the prompt, and keep only things I really need under "Must show". I did not lower the floor and rerun, because changing a limit after it fires makes it useless.

Cost is mostly startup. Each Job lived about 7 minutes. About 3.5 of that was provisioning and pulling the image, before the container even started. The remaining 3.5 minutes of RUNNING included loading the model and writing 25 cards and pictures. Five Jobs cost \$0.50 of GPU, and 100 reviews cost under one cent. Bigger groups would make each picture cheaper. The cost per accepted picture was about \$0.021 with the probe, or \$0.018 without it.

Two things broke on the way. My Nebius CLI was too old for `--follows-spot-price`, so I had to run `nebius update`. And the course judge sends two system messages in a row, which Gemma on Token Factory rejects with "Conversation roles must alternate". I wrote `factory.gemma_judge()`, which puts the instructions and the JSON format into one system message. Same model, same settings.

## Credits

The run uses the Module 3 helpers from the [course repo](https://github.com/DataTalksClub/production-ai-agents-for-media-generation) (MIT license): `batch_jobs.py`, `spot_resume.py`, `batch_costs.py`, `module2.py` and the `pause_worker.py` script. The notebook imports them from a local clone of that repo.
