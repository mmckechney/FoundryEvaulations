import json
from pathlib import Path
from typing import Any


ARTIFACTS_DIR = Path("artifacts")
PROFILES = ["cost", "balanced", "quality"]


def read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def score_from_pass_rates(pass_rates: dict[str, float]) -> float:
    if not pass_rates:
        return 0.0
    return sum(pass_rates.values()) / len(pass_rates)


def main() -> None:
    rows: list[dict[str, Any]] = []
    for profile in PROFILES:
        workflow = read_json(ARTIFACTS_DIR / f"workflow-summary-{profile}.json")
        evaluation = read_json(ARTIFACTS_DIR / f"eval-{profile}.json")
        if not workflow or not evaluation:
            continue

        pass_rates = evaluation.get("pass_rates", {})
        accuracy_index = score_from_pass_rates(pass_rates)
        avg_tokens = float(workflow.get("avg_total_tokens_per_ticket", 0.0))

        rows.append(
            {
                "profile": profile,
                "avg_tokens": avg_tokens,
                "coherence": float(pass_rates.get("coherence", 0.0)),
                "relevance": float(pass_rates.get("relevance", 0.0)),
                "groundedness": float(pass_rates.get("groundedness", 0.0)),
                "accuracy_index": accuracy_index,
                "report_url": evaluation.get("report_url", ""),
            }
        )

    if not rows:
        raise RuntimeError("No comparable profile outputs found. Run workflow and evaluation first.")

    rows.sort(key=lambda r: r["profile"])

    header = (
        "| Profile | Avg tokens / ticket (cost proxy) | Coherence pass rate | "
        "Relevance pass rate | Groundedness pass rate | Accuracy index |\n"
        "|---|---:|---:|---:|---:|---:|"
    )
    body = "\n".join(
        [
            (
                f"| {r['profile']} | {r['avg_tokens']:.1f} | {r['coherence']:.2%} | "
                f"{r['relevance']:.2%} | {r['groundedness']:.2%} | {r['accuracy_index']:.2%} |"
            )
            for r in rows
        ]
    )

    lowest_cost = min(rows, key=lambda r: r["avg_tokens"])
    highest_accuracy = max(rows, key=lambda r: r["accuracy_index"])

    lines = [
        "# Cost vs Accuracy Comparison",
        "",
        header,
        body,
        "",
        "## Interpretation",
        "",
        (
            f"- Lowest cost path: **{lowest_cost['profile']}** "
            f"({lowest_cost['avg_tokens']:.1f} avg tokens per ticket)."
        ),
        (
            f"- Highest accuracy path: **{highest_accuracy['profile']}** "
            f"({highest_accuracy['accuracy_index']:.2%} average pass rate across evaluators)."
        ),
        "- Use the cost profile for high-volume triage and the quality profile for high-risk tickets.",
        "",
        "## Report Links",
        "",
    ]

    for row in rows:
        if row["report_url"]:
            lines.append(f"- {row['profile']}: {row['report_url']}")

    output_path = ARTIFACTS_DIR / "final-comparison.md"
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote comparison report: {output_path}")


if __name__ == "__main__":
    main()
