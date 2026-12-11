---
name: check-subject
description: Check a draft Git commit subject against the example package's one-line style rules.
---

Check the supplied subject without editing the repository. Require one line.
After trimming surrounding whitespace, require 1 to 72 characters and no final
period. Report which checks failed. A style check gives no approval to commit.
