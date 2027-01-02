# ai-toolkit

- Clean up the Claude sessions we start for testing. Use `claude -p --no-session-persistence` when nothing needs resuming. Otherwise note each session ID, delete those sessions when the test ends, and check none are left in the pixel office if it's running.
