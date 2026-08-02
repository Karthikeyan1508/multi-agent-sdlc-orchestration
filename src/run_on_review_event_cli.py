import os

from .run_on_review_event import main

if __name__ == "__main__":
    # Read from env vars rather than argv/shell interpolation — comment bodies
    # are untrusted free text and may contain characters that break shell
    # quoting (or worse) if interpolated directly into a run: command.
    main(
        issue_number=int(os.environ["ISSUE_NUMBER"]),
        comment_body=os.environ["COMMENT_BODY"],
        actor=os.environ["ACTOR"],
    )
