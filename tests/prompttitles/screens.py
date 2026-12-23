"""Prompt screens as the agents draw them (invented content), each with the title and the command the tray must show:
   NAME: (harness, screen, whole question, what it is about)"""
R = "─" * 78
D = "╌" * 78
FOOT = "\n\n Esc to cancel · Tab to amend · ctrl+e to explain"
YN = "\n ❯ 1. Yes\n   2. No"

SCREENS = {
    "bash": ("claude", f"""● CI is green on the release branch. Merging now.

{R}
 Bash command

   gh pr merge 1207 --squash --delete-branch
   Merge the release PR

 Do you want to proceed?
 ❯ 1. Yes
   2. Yes, and don't ask again for gh pr merge commands in /home/u/shop
   3. No{FOOT}""", "Do you want to proceed?", "gh pr merge 1207 --squash --delete-branch\nMerge the release PR"),
    "bash-subagent": ("claude", f"""● The agent is running the tests.

{R}
 Bash command · from the general-purpose agent

   cd /home/u/shop && npm test -- --runInBand
   Run the unit tests

 Do you want to proceed?{YN}{FOOT}""", "Do you want to proceed?", "cd /home/u/shop && npm test -- --runInBand\nRun the unit tests"),
    # a command with a blank line in it is shown whole, and the note under it is not part of it
    "bash-lines": ("claude", f"""● Writing the config.

{R}
 Bash command

   cat > deploy.env <<'EOF'
   REGION=eu

     KEEP=3
   EOF
   Write the deploy settings

 This command writes outside the project

 Do you want to proceed?{YN}{FOOT}""", "Do you want to proceed?", "cat > deploy.env <<'EOF'\nREGION=eu\n\n  KEEP=3\nEOF\nWrite the deploy settings"),
    # the layout with a warning and a countdown: the command between the dashed lines, not the warning's box
    "bash-warning": ("claude", f"""● Bash(rm …)
  ⎿  Waiting…

{R}
 Bash command
 Run shell command
{D}
 │ rm -rf /tmp/shots /tmp/old-shots && mkdir -p
 │  /tmp/shots/p2
{D}
 │ Claude Code can't be sure it read this command the way the shell
 │ will, so it can't rule out a dangerous removal.
 ⚠ Claude Code will automatically block this request in 1:52, to avoid
 holding up an unattended session


 Do you want to proceed?{YN}{FOOT}""", "Do you want to proceed?", "rm -rf /tmp/shots /tmp/old-shots && mkdir -p\n /tmp/shots/p2"),
    "bash-bar": ("claude", f"""● Bash(git commit -qm "copy" && git fetch -q…)

 Bash command
 │ git commit -qm "copy" && git fetch -q
 │  && git rebase origin/main
{D}

 This shell -c script runs rm and could not be checked

 Do you want to proceed?{YN}
 tab to amend · esc to cancel""", "Do you want to proceed?", 'git commit -qm "copy" && git fetch -q\n && git rebase origin/main'),
    "edit": ("claude", f"""● Raising the limit.

{R}
 Edit file
 config/limits.json
{D}
 12 -  "max": 20
 12 +  "max": 40
{D}
 Do you want to make this edit to limits.json?
 ❯ 1. Yes
   2. Yes, allow all edits during this session (shift+tab)
   3. No{FOOT}""", "Do you want to make this edit to limits.json?", "config/limits.json"),
    "fetch": ("claude", f"""● Checking the docs.

{R}
 Fetch

   https://example.com/docs/rate-limits
   Claude wants to fetch content from example.com

 Do you want to allow Claude to fetch this content?{YN}{FOOT}""", "Do you want to allow Claude to fetch this content?",
              "https://example.com/docs/rate-limits\nClaude wants to fetch content from example.com"),
    # the question wraps, and its last line alone says nothing
    "question": ("claude", f"""● Two ways to finish the release.

{R}
 ☐ Release

The screenshots job fails on the new runner image because its fonts changed, and
the release is due at 18:00. The old image still passes.

How should I finish the
release CI run?

 ❯ 1. Pin the old image (Recommended)
     Same fonts as the baselines
   2. Take new baselines
     40 images to look through
   3. Type something.

Enter to select · ↑/↓ to navigate · Esc to cancel""",
                 "The screenshots job fails on the new runner image because its fonts changed, and the release is due at 18:00. "
                 "The old image still passes. How should I finish the release CI run?", ""),
    "trust": ("claude", f"""{R}
 Accessing workspace:

 C:\\Users\\someone\\Desktop

 Quick safety check: Is this a project you created or one you trust? (Like your
 own code, a well-known open source project, or work from your team). If not,
 take a moment to review what's in this folder first.

 Claude Code'll be able to read, edit, and execute files here.

 Security guide

 ❯ No, exit
   Yes, I trust this folder

 Enter to confirm · Esc to cancel""", "Is this a project you created or one you trust?", "C:\\Users\\someone\\Desktop"),
    "codex": ("codex", """● Running the browser suites

  Would you like to run the following command?

  Environment: local

  Reason: `/bin/bash -lc 'bash tests/all.sh'` requires approval: is this ok?

  $ nice -n 19 bash tests/all.sh composer tabs \\
      stream sketch
    decisions waiting

❯ 1. Yes, proceed (y)
  2. No, and tell Codex what to do differently (esc)""", "Would you like to run the following command?",
              "nice -n 19 bash tests/all.sh composer tabs \\\n    stream sketch\n  decisions waiting"),
    "pi": ("pi", f"""● Pushing.

{R}
 tokenbaton: pushes to a remote

   git push origin main

 Run it?
 → Yes, run it
   No
 ↑↓ navigate  enter select  escape/ctrl+c cancel""", "tokenbaton: pushes to a remote. Run it?", "git push origin main"),
}
