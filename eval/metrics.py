"""Independent comparisons. No production normaliser or scorer is imported."""


def labels(values):
    return {s.strip().casefold() for s in values}


def measure(row, gold):
    status = row["status"]
    empty = gold["status"] == "empty_input"
    valid = row["valid"]
    gap = row.get("gap", {})
    same = status == gold["status"]
    scores = {"schema_valid": int(valid), "status_correct": int(same),
              "coverage_exact": int(same and (empty or gap.get("coverage_percentage") ==
                                               gold["coverage_percentage"])),
              "completed": int(valid or (empty and same)),
              "latency_seconds": row["seconds"]}
    if row["tokens"] is not None:
        scores["tokens"] = row["tokens"]
    if empty:
        return scores
    actual = {(side, s) for side in ("resume", "jd") for s in labels(row.get(side, []))}
    expected = {(side, s) for side in ("resume", "jd") for s in labels(gold[side])}
    tp = len(actual & expected)
    scores.update(tp=tp, fp=len(actual - expected), fn=len(expected - actual),
                  precision=tp / len(actual) if actual else 0,
                  recall=tp / len(expected) if expected else 0,
                  f1=2 * tp / (len(actual) + len(expected)) if actual or expected else 0)
    for key in ("matched_skills", "missing_skills"):
        scores[key] = int(key in gap and labels(gap[key]) == labels(gold[key]))
    scores["counts_exact"] = int(all(gap.get(k) == gold[k] for k in
                                     ("matched_count", "missing_count", "required_count")))
    if gold["status"] == "scored":
        targets = labels(gold["missing_skills"] or gold["matched_skills"])
        questions = row.get("questions", [])
        named = labels(q["skill"] for q in questions)
        scores["question_targeting"] = int(
            valid and len(questions) == 3 and named <= targets
            and len(named) == min(3, len(targets))
            and all(q["skill"].casefold() in q["question"].casefold() for q in questions)
        )
    return scores
