"""Validate a manual correction without changing the source report."""
import argparse
import json
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from extract import Fields


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case: str
    before: dict[str, str]
    after: Fields
    note: str = Field(min_length=4, max_length=300)


def apply(report, patch):
    change = Submission.model_validate(patch)
    matches = [row for row in report["records"] if row["case"] == change.case]
    if len(matches) != 1 or matches[0]["prepared"]["fields"] != change.before:
        raise ValueError("Unknown case or stale snapshot")
    if len(change.note.strip()) < 4:
        raise ValueError("Supply a specific review reason")
    updated = change.after.model_dump()
    return dict(case=change.case, before=change.before, after=updated, note=change.note,
                changed=[k for k, value in updated.items() if value != change.before.get(k)],
                original_flags=matches[0]["prepared"]["review"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("patch", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        audited = apply(json.loads(args.report.read_text(encoding="utf-8")),
                        json.loads(args.patch.read_text(encoding="utf-8")))
        with args.output.open("x", encoding="utf-8") as dest:
            dest.write(json.dumps(audited, indent=2)+"\n")
    except (OSError, ValueError, ValidationError) as error:
        parser.error(str(error))
