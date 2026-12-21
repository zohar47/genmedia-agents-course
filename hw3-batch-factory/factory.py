"""HW3 controller: 200 orders in Spot Job groups, with run limits, one interruption and a resume.

Built on the course helpers in 03-batch-media-generation-at-scale/code (SpotBatch, spot_resume,
batch_costs). Every step is safe to rerun: Job receipts, the fingerprint snapshot, reviews and
the run state are all saved, so a kernel restart continues the same run.
"""

import json
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from batch_costs import review_picture
from batch_jobs import TERMINAL, Order, SpotBatch
from module2 import LLMPrice
from spot_resume import (
    cancel_and_wait,
    drawn_order_ids,
    fingerprints,
    finished_time,
    first_snapshot,
    job_info,
    save_json,
    submit_pausing_worker,
    wait_for_pictures,
)

REVIEW_RESERVE_USD = 0.0005  # per order, a generous allowance for one Gemma review
POLL_SECONDS = 15


@dataclass
class Limits:
    budget_usd: float
    deadline_minutes: float
    min_pass_rate: float
    spot_rate: float  # USD per H100-hour
    judge_price: LLMPrice


# The judge brief from the homework, with the drawn gift instead of the whole wishlist.
def brief_for(order: Order) -> str:
    return (
        f"Storybook scene: {order['prompt']}\n"
        f"Must show: a child using this gift: {order['gift']}.\n"
        "Must not show: lettering or logos."
    )


def now() -> datetime:
    return datetime.now(UTC)


# Run state lives next to the Job receipts so a restarted kernel picks it up.
def load_state(batch: SpotBatch) -> dict[str, Any]:
    path = batch.folder / "state.json"
    if path.exists():
        return json.loads(path.read_text())
    return {"jobs": {}, "assigned": {}, "done": [], "reviews": {}, "outcome": None,
            "started_at": None, "finished_at": None, "before": None}


def save_state(batch: SpotBatch, state: dict[str, Any]) -> None:
    (batch.folder / "state.json").write_text(json.dumps(state, indent=2))


# Refuse to rent a GPU if the worst case cannot fit the budget.
def check_budget(limits: Limits, parallel: int, order_count: int) -> float:
    worst = parallel * limits.deadline_minutes / 60 * limits.spot_rate
    worst += order_count * REVIEW_RESERVE_USD
    print(f"Worst-case estimate ${worst:.2f} vs budget ${limits.budget_usd:.2f}")
    if worst > limits.budget_usd:
        raise ValueError("Raise the budget or lower the deadline or parallelism before launch.")
    return worst


# Submit one group with the standard worker, recording the first submission time.
def submit(batch: SpotBatch, state: dict, label: str, orders: list[Order]) -> str:
    if state["started_at"] is None:
        state["started_at"] = now().isoformat()
    job_id = batch.submit(label, orders)
    state["jobs"][label] = job_id
    state["assigned"][label] = [o["id"] for o in orders]
    save_state(batch, state)
    return job_id


# Poll Jobs until all are terminal, cancelling them if the shared deadline passes.
def wait_all(jobs: dict[str, str], deadline_at: datetime) -> tuple[dict[str, str], bool]:
    states: dict[str, str] = {}
    while True:
        for label, job_id in jobs.items():
            if states.get(label) in TERMINAL:
                continue
            state = job_info(job_id)["status"]["state"]
            if states.get(label) != state:
                print(f"{now():%H:%M:%S}  {label}  {job_id}  {state}", flush=True)
            states[label] = state
        if all(s in TERMINAL for s in states.values()):
            return states, False
        if now() > deadline_at:
            for label, job_id in jobs.items():
                if states[label] not in TERMINAL:
                    states[label] = cancel_and_wait(job_id, label)
            return states, True
        time.sleep(POLL_SECONDS)


# Start the paused worker, cancel it after a few pictures and give the rest to a new Job.
def interrupt_and_resume(
    batch: SpotBatch, state: dict, label: str, orders: list[Order], pause_after: int
) -> tuple[str, str]:
    if state["started_at"] is None:
        state["started_at"] = now().isoformat()
    job_id = submit_pausing_worker(batch, label, orders, pause_after=pause_after)
    state["jobs"][label] = job_id
    state["assigned"][label] = [o["id"] for o in orders]
    save_state(batch, state)
    wait_for_pictures(batch, job_id, label, pause_after)
    cancel_and_wait(job_id, label)
    before = first_snapshot(batch, label=label)  # saves before-resume.json in the bucket
    state["before"] = sorted(before)
    remaining = [o for o in orders if o["id"] not in before]
    print(f"{label}: {len(before)} complete before the stop, {len(remaining)} go to the replacement")
    resume_label = f"{label}-resume"
    resume_id = submit(batch, state, resume_label, remaining)
    return resume_label, resume_id


# Give a Spot loss one retry with only the orders that lack a complete PNG.
def retry_missing(batch: SpotBatch, state: dict, label: str, orders: list[Order]) -> tuple[str, str] | None:
    have = fingerprints(batch, label)
    missing = [o for o in orders if o["id"] not in have]
    if not missing or label.endswith(("-retry", "-resume")):
        return None
    print(f"{label}: {len(missing)} orders missing after the Job stopped, retrying them once")
    retry_label = f"{label}-retry"
    return retry_label, submit(batch, state, retry_label, missing)


# Review every assigned order of one Job. Missing pictures cost nothing and count as MISSING.
async def review_label(batch: SpotBatch, state: dict, label: str, by_id: dict[str, Order], judge) -> None:
    job_id = state["jobs"][label]
    for order_id in state["assigned"][label]:
        order = by_id[order_id]
        review = await review_picture(batch, label, job_id, order, judge, brief=brief_for(order))
        if review["verdict"] != "MISSING" or order_id not in state["reviews"]:
            state["reviews"][order_id] = {**review, "label": label}
    save_state(batch, state)


def tally(state: dict) -> dict[str, Any]:
    reviews = state["reviews"].values()
    verdicts = Counter(r["verdict"] for r in reviews)
    reviewed = sum(r["verdict"] not in {"MISSING", "INVALID"} for r in reviews)
    return {"verdicts": dict(verdicts), "reviewed": reviewed, "accepted": verdicts["PASS"],
            "pass_rate": verdicts["PASS"] / reviewed if reviewed else None}


# GPU time from create to finish for every Job, including the cancelled one.
def job_seconds(batch: SpotBatch, state: dict) -> dict[str, float]:
    seconds = {}
    for label, job_id in state["jobs"].items():
        job = job_info(job_id)
        created = datetime.fromisoformat(job["metadata"]["created_at"])
        if job["status"]["state"] in TERMINAL:
            fallback = "before-resume.json" if label == state.get("interrupt") else None
            try:
                end = finished_time(batch, label, job, fallback_key=fallback)
            except ValueError:
                end = now()
        else:
            end = now()
        seconds[label] = (end - created).total_seconds()
    return seconds


def spend(batch: SpotBatch, state: dict, limits: Limits) -> dict[str, float]:
    gpu_s = sum(job_seconds(batch, state).values())
    gpu = gpu_s / 3600 * limits.spot_rate
    tokens_in = sum(r.get("tokens_in", 0) for r in state["reviews"].values())
    tokens_out = sum(r.get("tokens_out", 0) for r in state["reviews"].values())
    judge = limits.judge_price.cost(tokens_in, tokens_out)
    return {"gpu_hours": gpu_s / 3600, "gpu_usd": gpu, "judge_usd": judge, "total_usd": gpu + judge}


# The three limits, checked after every wave. Returns a stop reason or None.
def check_limits(batch: SpotBatch, state: dict, limits: Limits, timed_out: bool) -> str | None:
    started = datetime.fromisoformat(state["started_at"])
    elapsed = (now() - started).total_seconds() / 60
    cost = spend(batch, state, limits)
    counts = tally(state)
    rate = counts["pass_rate"]
    print(f"Check: {elapsed:.1f} min, ${cost['total_usd']:.3f}, "
          f"{counts['accepted']}/{counts['reviewed']} passed"
          + (f" ({rate:.0%})" if rate is not None else ""))
    if timed_out or elapsed > limits.deadline_minutes:
        return "job_timeout"
    if cost["total_usd"] > limits.budget_usd:
        return "budget_limit"
    if rate is not None and rate < limits.min_pass_rate:
        return "acceptance_rate_below_minimum"
    return None


async def run_factory(
    batch: SpotBatch,
    groups: dict[str, list[Order]],
    limits: Limits,
    judge,
    *,
    parallel: int,
    interrupt: str,
    pause_after: int,
) -> dict[str, Any]:
    """Run the groups in waves of `parallel` Jobs and stop early if a limit is hit."""
    state = load_state(batch)
    state["interrupt"] = interrupt
    state["records"] = sum(len(orders) for orders in groups.values())
    state["limits"] = {**asdict(limits), "judge_price": limits.judge_price.model_dump()}
    by_id = {o["id"]: o for orders in groups.values() for o in orders}
    if state["outcome"]:
        print("Run already finished:", state["outcome"])
        return state
    labels = list(groups)
    deadline_at = None
    for start in range(0, len(labels), parallel):
        wave = [label for label in labels[start:start + parallel] if label not in state["done"]]
        if not wave:
            continue
        jobs = {}
        for label in wave:
            if label != interrupt:
                jobs[label] = submit(batch, state, label, groups[label])
        if interrupt in wave:
            resume_label, resume_id = interrupt_and_resume(batch, state, interrupt, groups[interrupt], pause_after)
            jobs[interrupt] = state["jobs"][interrupt]
            jobs[resume_label] = resume_id
        if deadline_at is None:
            end = datetime.fromisoformat(state["started_at"]).timestamp() + limits.deadline_minutes * 60
            deadline_at = datetime.fromtimestamp(end, UTC)
        states, timed_out = wait_all(jobs, deadline_at)

        retries: dict[str, str] = {}
        if not timed_out:
            for label in wave:
                if label != interrupt and states[label] != "COMPLETED":
                    retry = retry_missing(batch, state, label, groups[label])
                    if retry:
                        retries[retry[0]] = retry[1]
            if retries:
                _, timed_out = wait_all(retries, deadline_at)

        for label in [*jobs, *retries]:
            await review_label(batch, state, label, by_id, judge)
        state["done"].extend(wave)
        save_state(batch, state)

        reason = check_limits(batch, state, limits, timed_out)
        if reason:
            state["outcome"] = reason
            break
    else:
        state["outcome"] = "queue_completed"
    state["finished_at"] = now().isoformat()
    save_state(batch, state)
    print("Outcome:", state["outcome"])
    return state


# Check what the replacement drew and that the original pictures did not change.
def verify_resume(batch: SpotBatch, state: dict) -> dict[str, Any]:
    interrupt = state["interrupt"]
    resume_label = f"{interrupt}-resume"
    before = first_snapshot(batch, label=interrupt)  # reads the saved snapshot back
    drawn = drawn_order_ids(batch, resume_label)
    originals = fingerprints(batch, interrupt)
    resumed = fingerprints(batch, resume_label)
    redrawn = sorted(drawn & set(before))
    unchanged = all(
        originals.get(i, {}).get("sha256") == before[i]["sha256"] for i in before
    )
    save_json(batch, "after-resume.json", {"first": originals, "resume": resumed})
    result = {
        "completed_before_interruption": sorted(before),
        "generated_on_resume": sorted(drawn),
        "assigned_to_resume": sorted(state["assigned"][resume_label]),
        "regenerated_ids": redrawn,
        "regenerated_count": len(redrawn),
        "originals_unchanged": unchanged,
    }
    return result


# Highest number of Jobs alive at the same moment, from their create and finish times.
def peak_parallel(batch: SpotBatch, state: dict) -> int:
    events = []
    for label, job_id in state["jobs"].items():
        job = job_info(job_id)
        created = datetime.fromisoformat(job["metadata"]["created_at"])
        seconds = job_seconds(batch, {**state, "jobs": {label: job_id}})[label]
        events += [(created.timestamp(), 1), (created.timestamp() + seconds, -1)]
    peak = active = 0
    for _, step in sorted(events, key=lambda e: (e[0], e[1])):
        active += step
        peak = max(peak, active)
    return peak


def build_summary(batch: SpotBatch, state: dict, limits: Limits, proof: dict) -> tuple[dict, dict]:
    complete = set()
    for label in state["jobs"]:
        complete |= set(fingerprints(batch, label))
    counts = tally(state)
    cost = spend(batch, state, limits)
    started = datetime.fromisoformat(state["started_at"])
    finished = datetime.fromisoformat(state["finished_at"])
    summary = {
        "records": state["records"],
        "completed_records": len(complete),
        "outcome": state["outcome"],
        "job_ids": list(state["jobs"].values()),
        "peak_parallel_jobs": peak_parallel(batch, state),
        "actual_wall_min": round((finished - started).total_seconds() / 60, 1),
        "total_cost_usd": round(cost["total_usd"], 4),
        "accepted_illustrations": counts["accepted"],
        "reviewed_illustrations": counts["reviewed"],
        "completed_before_interruption": proof["completed_before_interruption"],
        "generated_on_resume": proof["generated_on_resume"],
        "regenerated_count": proof["regenerated_count"],
    }
    details = {
        "run_id": batch.run_id,
        "jobs": state["jobs"],
        "job_seconds": job_seconds(batch, state),
        "limits": state["limits"],
        "cost": cost,
        "verdicts": counts["verdicts"],
        "pass_rate": counts["pass_rate"],
        "originals_unchanged": proof["originals_unchanged"],
        "started_at": state["started_at"],
        "finished_at": state["finished_at"],
    }
    save_json(batch, "summary.json", summary)
    save_json(batch, "run-details.json", details)
    return summary, details


# Gemma's chat template on Token Factory rejects two system messages in a row.
# module2.live_judge sends one for the instructions and one for the JSON format,
# so this judge folds both into a single system message. Same model, settings and instructions.
def gemma_judge():
    from module2 import INSTRUCTIONS, Review, judge_model
    from pydantic_ai import Agent, PromptedOutput

    template = (
        f"{INSTRUCTIONS}\n\n"
        "Always respond with a JSON object that's compatible with this schema:\n\n{schema}\n\n"
        "Don't include any text or Markdown fencing before or after."
    )
    response_format = {
        "type": "json_schema",
        "json_schema": {"name": "review", "schema": Review.model_json_schema()},
    }
    return Agent(
        judge_model(),
        output_type=PromptedOutput(Review, template=template),
        model_settings={"temperature": 0, "extra_body": {"response_format": response_format}},
    )
